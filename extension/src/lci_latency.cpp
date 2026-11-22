#include "benchmark.hpp"
#include <lci.hpp>

class LciChannel {
    lci::device_t device_;
    lci::comp_t cq_;
    int peer_;
    lci::tag_t tag_;

    void progress() const { lci::progress_x().device(device_)(); }

    template <class Post>
    void transfer(Post post, void* buffer, int length, bool receive)
    {
        lci::status_t status;
        // The PBS launch also has a wall-clock timeout. This limit bounds
        // application-side polling if the transport never produces a completion.
        unsigned polls = 0;
        do {
            status = post();
            if (status.is_retry())
                progress();
            require(++polls < 100000000, "LCI post retry limit");
        } while (status.is_retry());
        require(status.is_posted(), "expected a queued LCI operation");
        polls = 0;
        do {
            status = lci::cq_pop(cq_);
            if (status.is_retry())
                progress();
            require(++polls < 100000000, "LCI completion retry limit");
        } while (status.is_retry());
        require(status.is_done() && status.user_context == this, "incorrect LCI completion context");
        if (receive) {
            require(status.rank == peer_ && status.tag == tag_ && status.is_buffer(),
                    "incorrect LCI receive completion");
            const auto data = status.data.get_buffer(lci::data_t::get_semantic_t::view);
            require(data.base == buffer && data.size == size_t(length), "incorrect LCI receive buffer");
        }
    }

public:
    LciChannel(lci::device_t device, int peer, int tag)
        : device_(device), cq_(lci::alloc_cq()), peer_(peer), tag_(tag) {}

    LciChannel(const LciChannel&) = delete;
    LciChannel& operator=(const LciChannel&) = delete;
    ~LciChannel() { lci::free_comp(&cq_); }

    void send(void* data, int length)
    {
        transfer([&] {
            return lci::post_send_x(peer_, data, length, tag_, cq_)
                .device(device_).user_context(this).allow_done(false)();
        }, data, length, false);
    }

    void recv(void* data, int length)
    {
        transfer([&] {
            return lci::post_recv_x(peer_, data, length, tag_, cq_)
                .device(device_).user_context(this).allow_done(false)();
        }, data, length, true);
    }
};

class LciTransport {
    lci::device_t device_;

public:
    LciTransport()
    {
        lci::g_runtime_init_x().alloc_default_device(false)();
        require(lci::get_rank_n() == 2, "need exactly two LCI ranks");
        device_ = lci::alloc_device();
    }

    ~LciTransport()
    {
        lci::free_device(&device_);
        lci::g_runtime_fina();
    }

    int rank() const { return lci::get_rank_me(); }
    void barrier() { lci::barrier_x().device(device_)(); }
    LciChannel channel(int id) const { return LciChannel(device_, 1 - rank(), id); }
};

int main(int argc, char** argv) { return run_probe<LciTransport>(argc, argv); }
