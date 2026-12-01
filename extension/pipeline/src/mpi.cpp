#include "transport.hpp"
#include "../../src/mpi_transport.hpp"

namespace pipeline {
class Mpi final : public Transport {
    MpiTransport runtime_;
    bool dedicated_;
    Background background_;
    std::array<MPI_Request, streams> requests_;

    static int private_vcis(bool dedicated, const Background& background)
    {
        return 2 * int(dedicated) + int(background.isolated);
    }

public:
    Mpi(bool dedicated, const Background& background)
        : runtime_(private_vcis(dedicated, background) > 0, private_vcis(dedicated, background)),
          dedicated_(dedicated), background_(background)
    {
        requests_.fill(MPI_REQUEST_NULL);
        for (int stream = 0; stream < 2 + int(background.enabled()); ++stream) {
            const auto comm = runtime_.communicator(resource(stream));
            const int pool = MpiChannel(comm, 1 - rank(), stream * 64).verify_pool(rank());
            require(pool == resource(stream), "pipeline MPI setup receive VCI differs");
        }
    }
    int rank() const override { return runtime_.rank(); }
    int resource(int stream) const override
    {
        if (stream != 2)
            return dedicated_ ? stream + 1 : 0;
        return background_.isolated ? private_vcis(dedicated_, background_) : resource(background_.source);
    }
    void barrier() override { runtime_.barrier(); }
    void prepare(int, void*, size_t, int) override {}
    bool post(Transfer& task) override
    {
        auto& request = requests_[task.stream];
        require(request == MPI_REQUEST_NULL, "overlapping MPI operations on one stream");
        const auto comm = runtime_.communicator(resource(task.stream));
        if (task.receive) {
            mpi_check(MPI_Irecv(task.buffer, task.bytes, MPI_BYTE, 1 - rank(), task.tag, comm, &request));
            // An unexpected eager message can complete immediately on a generic
            // completed request. That path has no UCX receive pool to decode.
            int complete;
            mpi_check(MPI_Request_get_status(request, &complete, MPI_STATUS_IGNORE));
            if (!complete)
                require(mpi_request_pool(request) == resource(task.stream),
                        "pipeline MPI live receive VCI differs");
        } else {
            mpi_check(MPI_Isend(task.buffer, task.bytes, MPI_BYTE, 1 - rank(), task.tag, comm, &request));
        }
        return true;
    }
    bool poll(Transfer& task) override
    {
        MPI_Status status;
        int complete;
        mpi_check(MPI_Test(&requests_[task.stream], &complete, &status));
        if (complete && task.receive) {
            int count;
            mpi_check(MPI_Get_count(&status, MPI_BYTE, &count));
            require(count == task.bytes && status.MPI_SOURCE == 1 - rank() &&
                    status.MPI_TAG == task.tag, "incorrect MPI pipeline receive");
        }
        return complete;
    }
    void progress() override {} // Each pending request is driven by MPI_Test.
};

std::unique_ptr<Transport> connect(bool dedicated, const Background& background)
{
    return std::make_unique<Mpi>(dedicated, background);
}
}
