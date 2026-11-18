#!/usr/bin/env python3
"""Apply reviewed correctness and placement fixes to the archived benchmark."""
import pathlib
import sys

p = pathlib.Path(sys.argv[1]) / 'examples/pingpong_mt.cpp'
s = p.read_text()
if '// NHPC placement and ownership fixes' in s:
    sys.exit(0)
original = s
s = s.replace('#include <iostream>', '#include <iostream>\n#include <sstream>\n#include <sched.h>')
needle = 'void worker_thread_fn(int worker_id)\n{'
assert s.count(needle) == 1
s = s.replace(needle, needle + '''
  // NHPC placement and ownership fixes: pin before allocating/touching memory.
  if (const char* cpu_list = getenv("NHPC_CPU_LIST")) {
    std::stringstream input(cpu_list);
    std::string item;
    std::vector<int> cpus;
    while (std::getline(input, item, ',')) cpus.push_back(std::stoi(item));
    if (worker_id >= static_cast<int>(cpus.size())) abort();
    set_affinity(pthread_self(), cpus[worker_id]);
  }
''')
# Official code released received active-message buffers only in test mode,
# leaking one allocation per iteration during performance measurements.
needle = '''              free(rreq.buffer);
            }
          }
        }'''
assert s.count(needle) == 2
s = s.replace(needle, '''            }
          }
          if (config.op == lcw::op_t::PUT) free(rreq.buffer);
        }''')
needle = '''  lcw::free_cq(scq);'''
assert s.count(needle) == 1
# Per-size send and receive buffers are also owned by this benchmark.
needle2 = '''  }
  lcw::free_cq(scq);'''
assert s.count(needle2) == 1
s = s.replace(needle2, '''    free(send_buffer);
    free(recv_buffer);
  }
  lcw::free_cq(scq);''')
needle = 'assert(rreq.device == device.device);'
assert s.count(needle) == 1
s = s.replace(needle, 'assert(rreq.device == device.device || rreq.op == lcw::op_t::PUT_SIGNAL);')
p.write_text(s)
import difflib
diff = ''.join(difflib.unified_diff(original.splitlines(True), s.splitlines(True),
                                 fromfile='official/pingpong_mt.cpp', tofile='patched/pingpong_mt.cpp'))
(p.parent.parent / 'nhpc-benchmark.patch').write_text(diff)
print(diff)
