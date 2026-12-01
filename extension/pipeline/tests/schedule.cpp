#include "../src/schedule.hpp"
#include <cassert>
#include <cstdio>

using namespace pipeline;

int main()
{
    for (const int count : {1, 2, 4, 8, 32}) {
        for (const bool serialized : {false, true}) {
            for (int rank = 0; rank < 2; ++rank) {
                const auto actions = schedule(rank, count, serialized);
                assert(actions.size() == size_t(2 * count));
                int forwards = 0, backwards = 0;
                for (const auto action : actions) {
                    if (action.pass == Pass::forward) {
                        assert(action.microbatch == forwards++);
                        assert(forwards - backwards <= (rank == 0 && !serialized ? 2 : 1));
                    } else {
                        assert(action.microbatch == backwards++);
                        assert(backwards <= forwards);
                    }
                    if (!serialized && count > 1 && count <= 8 && count != 1)
                        std::printf("%d,%d,%s,%d,%s\n", count, rank,
                            action.pass == Pass::forward ? "F" : "B", action.microbatch,
                            action.phase == Phase::warmup ? "warmup" :
                            action.phase == Phase::drain ? "drain" : "steady");
                }
                assert(forwards == count && backwards == count);
                if (rank == 0 && !serialized && count > 1) {
                    assert(actions.front().phase == Phase::warmup);
                    assert(actions.back().phase == Phase::drain);
                }
            }
        }
    }
}
