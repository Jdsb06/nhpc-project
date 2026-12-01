// Local correctness backend. PBS runs use the LCI and MPICH binaries.
#include "transport.hpp"
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>

namespace pipeline {
class Local final : public Transport {
    int rank_, fd_;
    bool dedicated_;
    std::array<int, 2> transferred_{};
public:
    explicit Local(bool dedicated)
        : rank_(number(std::getenv("PIPELINE_LOCAL_RANK"), 0, 1)),
          fd_(number(std::getenv("PIPELINE_LOCAL_FD"), 0, 1000000)), dedicated_(dedicated)
    {
        require(fcntl(fd_, F_SETFL, O_NONBLOCK) == 0, "local nonblocking socket");
    }
    ~Local() override { close(fd_); }
    int rank() const override { return rank_; }
    int resource(int stream) const override { return dedicated_ ? stream : 0; }
    void barrier() override
    {
        char byte = 'B';
        pollfd descriptor{fd_, POLLIN, 0};
        require(write(fd_, &byte, 1) == 1 && ::poll(&descriptor, 1, 10000) == 1 &&
                read(fd_, &byte, 1) == 1 && byte == 'B', "local barrier");
    }
    void prepare(int, void*, size_t, int) override {}
    bool post(Transfer& task) override
    {
        transferred_[task.stream] = 0;
        return true;
    }
    bool poll(Transfer& task) override
    {
        int& offset = transferred_[task.stream];
        auto* data = static_cast<char*>(task.buffer) + offset;
        const auto count = task.receive
            ? read(fd_, data, task.bytes - offset)
            : write(fd_, data, task.bytes - offset);
        if (count < 0 && (errno == EAGAIN || errno == EINTR))
            return false;
        require(count > 0, "closed or failed local pipeline socket");
        offset += int(count);
        return offset == task.bytes;
    }
    void progress() override {}
};

std::unique_ptr<Transport> connect(bool dedicated)
{
    require(std::getenv("PIPELINE_LOCAL_RANK") && std::getenv("PIPELINE_LOCAL_FD"),
            "use the two-process local launcher");
    return std::make_unique<Local>(dedicated);
}
}
