#pragma once

#include "benchmark.hpp"
#include <mpi.h>

inline void mpi_check(int status)
{
    if (status != MPI_SUCCESS) {
        char error[MPI_MAX_ERROR_STRING];
        int length = 0;
        MPI_Error_string(status, error, &length);
        std::fprintf(stderr, "MPI error: %.*s\n", length, error);
        MPI_Abort(MPI_COMM_WORLD, 1);
        std::abort();
    }
}

// MPICH 4.3.0: ucx_recv.h selects vci_dst and mpir_request.h encodes the pool.
inline int mpi_request_pool(MPI_Request request)
{
    const auto handle = static_cast<unsigned>(request);
    return (handle & 0x02000000U) ? (handle & 0x01f80000U) >> 19 : 0;
}

class MpiChannel {
    MPI_Comm comm_;
    int peer_;
    int tag_;

public:
    MpiChannel(MPI_Comm comm, int peer, int tag)
        : comm_(comm), peer_(peer), tag_(tag) {}

    void prepare(void*, int) {}
    void release() {}

    // MPICH 4.3.0 ucx_recv.h allocates live receive requests from vci_dst.
    // The pool encoding is from MPIR_REQUEST_POOL_FROM_HANDLE in mpir_request.h.
    int verify_pool(int rank)
    {
        MPI_Request request;
        uint64_t received, sent = 0x51a4e0f7 + rank;
        mpi_check(MPI_Irecv(&received, sizeof(received), MPI_BYTE, peer_, tag_, comm_, &request));
        const int pool = mpi_request_pool(request);
        mpi_check(MPI_Barrier(MPI_COMM_WORLD));  // Ensure both receives are pending before any send.
        send(&sent, sizeof(sent));
        MPI_Status status;
        mpi_check(MPI_Wait(&request, &status));
        require(received == 0x51a4e0f7U + unsigned(peer_), "MPI mapping exchange payload");
        return int(pool);
    }

    void send(void* data, int length, int offset = 0)
    {
        MPI_Request request;
        mpi_check(MPI_Isend(data, length, MPI_BYTE, peer_, tag_ + offset, comm_, &request));
        mpi_check(MPI_Wait(&request, MPI_STATUS_IGNORE));
    }

    void recv(void* data, int length, int offset = 0)
    {
        MPI_Request request;
        MPI_Status status;
        mpi_check(MPI_Irecv(data, length, MPI_BYTE, peer_, tag_ + offset, comm_, &request));
        mpi_check(MPI_Wait(&request, &status));
        int received;
        mpi_check(MPI_Get_count(&status, MPI_BYTE, &received));
        require(status.MPI_SOURCE == peer_ && status.MPI_TAG == tag_ + offset && received == length,
                "incorrect MPI receive completion");
    }
};

class MpiTransport {
    int rank_;
    int workers_;
    bool dedicated_;
    std::array<MPI_Comm, 8> comms_;

    int cvar(const char* name)
    {
        int index, count, value;
        MPI_T_cvar_handle handle;
        mpi_check(MPI_T_cvar_get_index(name, &index));
        mpi_check(MPI_T_cvar_handle_alloc(index, nullptr, &handle, &count));
        require(count == 1, "expected scalar MPI control variable");
        mpi_check(MPI_T_cvar_read(handle, &value));
        mpi_check(MPI_T_cvar_handle_free(&handle));
        return value;
    }

public:
    MpiTransport(bool dedicated, int workers) : workers_(workers), dedicated_(dedicated)
    {
        int provided, size;
        require(MPI_Init_thread(nullptr, nullptr, MPI_THREAD_MULTIPLE, &provided) == MPI_SUCCESS,
                "MPI_Init_thread failed");
        mpi_check(MPI_Comm_set_errhandler(MPI_COMM_WORLD, MPI_ERRORS_RETURN));
        mpi_check(MPI_Comm_rank(MPI_COMM_WORLD, &rank_));
        mpi_check(MPI_Comm_size(MPI_COMM_WORLD, &size));
        require(size == 2 && provided == MPI_THREAD_MULTIPLE, "need two ranks and MPI_THREAD_MULTIPLE");
        char version[MPI_MAX_LIBRARY_VERSION_STRING];
        int version_length;
        mpi_check(MPI_Get_library_version(version, &version_length));
        require(std::string(version, version_length).find("MPICH Version:") != std::string::npos &&
                std::string(version, version_length).find("4.3.0") != std::string::npos,
                "VCI request-pool verification requires MPICH 4.3.0");
        int level;
        mpi_check(MPI_T_init_thread(MPI_THREAD_SINGLE, &level));
        require(cvar("MPIR_CVAR_CH4_NUM_VCIS") == (dedicated_ ? workers_ + 1 : 1),
                "wrong number of implicit VCIs");
        require(cvar("MPIR_CVAR_CH4_RESERVE_VCIS") == 0, "expected no reserved VCIs");
        require(cvar("MPIR_CVAR_CH4_GLOBAL_PROGRESS") == 0, "global MPI progress must be disabled");
        mpi_check(MPI_T_finalize());
        if (dedicated_) {
            // The installed MPICH selects a VCI from the communicator sequence.
            // Discover the allocation using live UCX requests on both ranks.
            comms_.fill(MPI_COMM_NULL);
            int mapped = 0;
            for (int attempt = 0; attempt < 2 * (workers_ + 1) && mapped < workers_; ++attempt) {
                MPI_Comm candidate;
                mpi_check(MPI_Comm_dup(MPI_COMM_WORLD, &candidate));
                const int pool = MpiChannel(candidate, 1 - rank_, 0).verify_pool(rank_);
                int peer_pool;
                mpi_check(MPI_Sendrecv(&pool, 1, MPI_INT, 1 - rank_, 100,
                                      &peer_pool, 1, MPI_INT, 1 - rank_, 100,
                                      MPI_COMM_WORLD, MPI_STATUS_IGNORE));
                require(pool == peer_pool && pool >= 0 && pool <= workers_,
                        "communicator has incompatible VCI mappings");
                if (pool && comms_[pool - 1] == MPI_COMM_NULL) {
                    comms_[pool - 1] = candidate;
                    ++mapped;
                } else {
                    mpi_check(MPI_Comm_free(&candidate));
                }
            }
            require(mapped == workers_, "could not map dedicated MPI communicators");
        }
    }

    ~MpiTransport()
    {
        if (dedicated_) {
            for (int i = workers_ - 1; i >= 0; --i)
                mpi_check(MPI_Comm_free(&comms_[i]));
        }
        mpi_check(MPI_Finalize());
    }
    int rank() const { return rank_; }
    void barrier() { mpi_check(MPI_Barrier(MPI_COMM_WORLD)); }
    MPI_Comm communicator(int id) const
    {
        return id && dedicated_ ? comms_[id - 1] : MPI_COMM_WORLD;
    }
    MpiChannel channel(int id) const
    {
        return MpiChannel(communicator(id), 1 - rank_, id);
    }
    void verify() const
    {
        for (int id = 0; id <= workers_; ++id) {
            const int pool = channel(id).verify_pool(rank_);
            require(pool == (dedicated_ ? id : 0), "actual MPICH receive VCI differs from expected");
            std::fprintf(stderr, "RESOURCE rank=%d lane=%d vci=%d\n", rank_, id, pool);
        }
    }
};

