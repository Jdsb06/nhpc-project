#include "benchmark.hpp"
#include <lci.hpp>

class LciChannel {
    lci::device_t device_;
    lci::comp_t cq_;
    lci::mr_t mr_;
    int peer_;
    lci::tag_t tag_;

    void progress() const { lci::progress_x().device(device_)(); }

    template <class Post>
    void transfer(Post post, void* buffer, int length, bool receive, lci::tag_t tag)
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
            require(status.rank == peer_ && status.tag == tag && status.is_buffer(),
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

    void prepare(void* data, int length)
    {
        if (length == 1048576)
            mr_ = lci::register_memory_x(data, length).device(device_)();
    }

    void release()
    {
        if (!mr_.is_empty())
            lci::deregister_memory(&mr_);
    }

    void send(void* data, int length, int offset = 0)
    {
        transfer([&] {
            return lci::post_send_x(peer_, data, length, tag_ + offset, cq_)
                .device(device_).mr(mr_).user_context(this).allow_done(false)();
        }, data, length, false, tag_ + offset);
    }

    void recv(void* data, int length, int offset = 0)
    {
        transfer([&] {
            return lci::post_recv_x(peer_, data, length, tag_ + offset, cq_)
                .device(device_).mr(mr_).user_context(this).allow_done(false)();
        }, data, length, true, tag_ + offset);
    }
};

class LciTransport {
    std::vector<lci::device_t> devices_;
    int workers_;
    bool dedicated_;

    lci::device_t device(int id) const { return devices_[dedicated_ ? id : 0]; }

public:
    LciTransport(bool dedicated, int workers) : workers_(workers), dedicated_(dedicated)
    {
        lci::g_runtime_init_x().alloc_default_device(false)();
        require(lci::get_rank_n() == 2, "need exactly two LCI ranks");
        for (int i = 0; i < (dedicated_ ? workers_ + 1 : 1); ++i) {
            auto created = lci::alloc_device();
            for (auto previous : devices_)
                require(previous.get_attr_uid() != created.get_attr_uid(), "duplicate LCI device UID");
            devices_.push_back(created);
        }
    }

    ~LciTransport()
    {
        for (auto it = devices_.rbegin(); it != devices_.rend(); ++it)
            lci::free_device(&*it);
        lci::g_runtime_fina();
    }

    int rank() const { return lci::get_rank_me(); }
    void barrier() { lci::barrier_x().device(device(0))(); }
    LciChannel channel(int id) const { return LciChannel(device(id), 1 - rank(), id); }
    void verify() const
    {
        for (int id = 0; id <= workers_; ++id)
            std::fprintf(stderr, "RESOURCE rank=%d lane=%d device=%d\n",
                         rank(), id, device(id).get_attr_uid());
    }
};

int main(int argc, char** argv) { return run_probe<LciTransport>(argc, argv); }
