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

class MpiChannel {
    MPI_Comm comm_;
    int peer_;
    int tag_;

public:
    MpiChannel(MPI_Comm comm, int peer, int tag)
        : comm_(comm), peer_(peer), tag_(tag) {}

    void send(void* data, int length)
    {
        MPI_Request request;
        mpi_check(MPI_Isend(data, length, MPI_BYTE, peer_, tag_, comm_, &request));
        mpi_check(MPI_Wait(&request, MPI_STATUS_IGNORE));
    }

    void recv(void* data, int length)
    {
        MPI_Request request;
        MPI_Status status;
        mpi_check(MPI_Irecv(data, length, MPI_BYTE, peer_, tag_, comm_, &request));
        mpi_check(MPI_Wait(&request, &status));
        int received;
        mpi_check(MPI_Get_count(&status, MPI_BYTE, &received));
        require(status.MPI_SOURCE == peer_ && status.MPI_TAG == tag_ && received == length,
                "incorrect MPI receive completion");
    }
};

class MpiTransport {
    int rank_;

public:
    MpiTransport()
    {
        int provided, size;
        require(MPI_Init_thread(nullptr, nullptr, MPI_THREAD_MULTIPLE, &provided) == MPI_SUCCESS,
                "MPI_Init_thread failed");
        mpi_check(MPI_Comm_set_errhandler(MPI_COMM_WORLD, MPI_ERRORS_RETURN));
        mpi_check(MPI_Comm_rank(MPI_COMM_WORLD, &rank_));
        mpi_check(MPI_Comm_size(MPI_COMM_WORLD, &size));
        require(size == 2 && provided == MPI_THREAD_MULTIPLE, "need two ranks and MPI_THREAD_MULTIPLE");
    }

    ~MpiTransport() { mpi_check(MPI_Finalize()); }
    int rank() const { return rank_; }
    void barrier() { mpi_check(MPI_Barrier(MPI_COMM_WORLD)); }
    MpiChannel channel(int id) const { return MpiChannel(MPI_COMM_WORLD, 1 - rank_, id); }
};

int main(int argc, char** argv) { return run_probe<MpiTransport>(argc, argv); }
