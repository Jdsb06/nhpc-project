#include <mpi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
  int level, rank, n, len;
  char host[MPI_MAX_PROCESSOR_NAME] = {0}, version[MPI_MAX_LIBRARY_VERSION_STRING];
  MPI_Init_thread(&argc, &argv, MPI_THREAD_MULTIPLE, &level);
  MPI_Comm_rank(MPI_COMM_WORLD, &rank);
  MPI_Comm_size(MPI_COMM_WORLD, &n);
  MPI_Get_processor_name(host, &len);
  MPI_Get_library_version(version, &len);
  printf("rank=%d size=%d host=%s thread_provided=%d required=%d\n", rank, n, host, level, MPI_THREAD_MULTIPLE);
  if (rank == 0) printf("%s\n", version);
  if (level != MPI_THREAD_MULTIPLE || n != 2) MPI_Abort(MPI_COMM_WORLD, 2);
  char peer_host[MPI_MAX_PROCESSOR_NAME];
  MPI_Sendrecv(host, MPI_MAX_PROCESSOR_NAME, MPI_CHAR, 1-rank, 8,
               peer_host, MPI_MAX_PROCESSOR_NAME, MPI_CHAR, 1-rank, 8,
               MPI_COMM_WORLD, MPI_STATUS_IGNORE);
  if (strcmp(host, peer_host) == 0) MPI_Abort(MPI_COMM_WORLD, 4);
  int tlevel, index, count, actual_vcis;
  MPI_T_cvar_handle handle;
  if (MPI_T_init_thread(MPI_THREAD_SINGLE, &tlevel) != MPI_SUCCESS ||
      MPI_T_cvar_get_index("MPIR_CVAR_CH4_NUM_VCIS", &index) != MPI_SUCCESS ||
      MPI_T_cvar_handle_alloc(index, NULL, &handle, &count) != MPI_SUCCESS ||
      MPI_T_cvar_read(handle, &actual_vcis) != MPI_SUCCESS) MPI_Abort(MPI_COMM_WORLD, 5);
  const char *requested = getenv("MPIR_CVAR_CH4_NUM_VCIS");
  printf("rank=%d actual_CH4_NUM_VCIS=%d requested=%s\n", rank, actual_vcis, requested ? requested : "default");
  if (requested && actual_vcis != atoi(requested)) MPI_Abort(MPI_COMM_WORLD, 6);
  MPI_T_cvar_handle_free(&handle);
  MPI_T_finalize();
  unsigned long sent = 0x12345678UL + rank, received = 0;
  MPI_Sendrecv(&sent, 1, MPI_UNSIGNED_LONG, 1-rank, 7,
               &received, 1, MPI_UNSIGNED_LONG, 1-rank, 7, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
  if (received != 0x12345678UL + 1-rank) MPI_Abort(MPI_COMM_WORLD, 3);
  printf("rank=%d CORRECTNESS_PASS\n", rank);
  MPI_Finalize();
  return 0;
}
