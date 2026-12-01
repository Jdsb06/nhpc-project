// Local correctness backend. PBS runs use the LCI and MPICH binaries.
#include "transport.hpp"
#include <fcntl.h>
#include <poll.h>
#include <unistd.h>

namespace pipeline {
class Local final : public Transport {
    int rank_, fd_, background_fd_ = -1;
    bool dedicated_;
    std::array<int, streams> transferred_{};
    Background background_;
public:
    Local(bool dedicated, const Background& background)
        : rank_(number(std::getenv("PIPELINE_LOCAL_RANK"), 0, 1)),
          fd_(number(std::getenv("PIPELINE_LOCAL_FD"), 0, 1000000)), dedicated_(dedicated),
          background_(background)
    {
        require(fcntl(fd_, F_SETFL, O_NONBLOCK) == 0, "local nonblocking socket");
        if (background.transfers()) {
            const char* fd = std::getenv("PIPELINE_LOCAL_BACKGROUND_FD");
            require(fd, "missing local background socket");
            background_fd_ = number(fd, 0, 1000000);
            require(fcntl(background_fd_, F_SETFL, O_NONBLOCK) == 0, "local background socket mode");
        }
    }
    ~Local() override
    {
        close(fd_);
        if (background_fd_ >= 0)
            close(background_fd_);
    }
    int rank() const override { return rank_; }
    int resource(int stream) const override
    {
        if (stream != 2)
            return dedicated_ ? stream : 0;
        return background_.isolated ? 2 : resource(background_.source);
    }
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
        const int socket = task.stream == 2 ? background_fd_ : fd_;
        const auto count = task.receive
            ? read(socket, data, task.bytes - offset)
            : write(socket, data, task.bytes - offset);
        if (count < 0 && (errno == EAGAIN || errno == EINTR))
            return false;
        require(count > 0, "closed or failed local pipeline socket");
        offset += int(count);
        return offset == task.bytes;
    }
    void progress() override {}
};

std::unique_ptr<Transport> connect(bool dedicated, const Background& background)
{
    require(std::getenv("PIPELINE_LOCAL_RANK") && std::getenv("PIPELINE_LOCAL_FD"),
            "use the two-process local launcher");
    return std::make_unique<Local>(dedicated, background);
}
}
