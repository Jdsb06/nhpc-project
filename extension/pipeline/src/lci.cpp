#include "transport.hpp"
#include <lci.hpp>

namespace pipeline {
class Lci final : public Transport {
    std::vector<lci::device_t> devices_;
    std::array<lci::comp_t, 2> queues_;
    std::array<lci::mr_t, 2> registration_;

    lci::device_t device(int stream) const { return devices_[devices_.size() == 2 ? stream : 0]; }

public:
    explicit Lci(bool dedicated)
    {
        lci::g_runtime_init_x().alloc_default_device(false)();
        require(lci::get_rank_n() == 2, "need two LCI ranks");
        for (int i = 0; i < (dedicated ? 2 : 1); ++i)
            devices_.push_back(lci::alloc_device());
        require(!dedicated || resource(0) != resource(1), "duplicate LCI device UID");
        for (auto& queue : queues_)
            queue = lci::alloc_cq();
    }
    ~Lci() override
    {
        for (auto& queue : queues_)
            lci::free_comp(&queue);
        for (auto it = devices_.rbegin(); it != devices_.rend(); ++it)
            lci::free_device(&*it);
        lci::g_runtime_fina();
    }

    int rank() const override { return lci::get_rank_me(); }
    int resource(int stream) const override { return device(stream).get_attr_uid(); }
    void barrier() override { lci::barrier_x().device(device(0))(); }
    void prepare(int stream, void* base, size_t bytes, int message_bytes) override
    {
        // The established 65,664 B packet configuration carries 64 KiB eagerly.
        // Register the contiguous backing slab once for larger messages.
        if (message_bytes > 65536)
            registration_[stream] = lci::register_memory_x(base, bytes).device(device(stream))();
    }
    void release() override
    {
        for (auto& mr : registration_)
            if (!mr.is_empty())
                lci::deregister_memory(&mr);
    }
    bool post(Transfer& task) override
    {
        const int stream = task.stream;
        auto status = task.receive
            ? lci::post_recv_x(1 - rank(), task.buffer, task.bytes, task.tag, queues_[stream])
                  .device(device(stream)).mr(registration_[stream]).user_context(&task).allow_done(false)()
            : lci::post_send_x(1 - rank(), task.buffer, task.bytes, task.tag, queues_[stream])
                  .device(device(stream)).mr(registration_[stream]).user_context(&task).allow_done(false)();
        if (status.is_retry())
            return false;
        require(status.is_posted(), "expected a queued LCI operation");
        return true;
    }
    bool poll(Transfer& task) override
    {
        auto status = lci::cq_pop(queues_[task.stream]);
        if (status.is_retry())
            return false;
        require(status.is_done() && status.user_context == &task, "incorrect LCI completion context");
        if (task.receive) {
            require(status.rank == 1 - rank() && status.tag == lci::tag_t(task.tag) && status.is_buffer(),
                    "incorrect LCI receive metadata");
            const auto data = status.data.get_buffer(lci::data_t::get_semantic_t::view);
            require(data.base == task.buffer && data.size == size_t(task.bytes),
                    "incorrect LCI receive buffer");
        }
        return true;
    }
    void progress() override
    {
        for (const auto dev : devices_)
            lci::progress_x().device(dev)();
    }
};

std::unique_ptr<Transport> connect(bool dedicated) { return std::make_unique<Lci>(dedicated); }
}
