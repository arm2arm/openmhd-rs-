/* Single-pod MPICH preflight, one process per MPI rank. */
#include <mpi.h>
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv) {
    int rank, size, support, sum;
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &support);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    int bit = rank < 3 ? 1 << rank : 0;
    MPI_Allreduce(&bit, &sum, 1, MPI_INT, MPI_SUM, MPI_COMM_WORLD);
    printf("world=%d rank=%d pid=%d sum=%d support=%d\n",
           size, rank, (int)getpid(), sum, support);
    MPI_Finalize();
    return size != 3 || sum != 7 || support < MPI_THREAD_FUNNELED;
}
