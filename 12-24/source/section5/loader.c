#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdlib.h>
#define OFF_ME 0x55
#define OFF_EXECUTOR 0x449
#define LOAD_SIZE 0xa000

int main(int argc, char **argv) {
  void *me = &main;
  char file[] = "/tmp/loader";
  char err_load[] = "err open load";
  char err_frag[] = "err open frag";
  int fd = open(file, O_WRONLY|O_CREAT, 0644);
  if (fd == -1) {
    write(2, err_load, 14);
    exit(1);
  }
  write(fd, me - OFF_ME, 0x1000);

  char bin[] = "/tmp/frag";
  char lets[] = "call frag\n";
  int load = open(bin, O_RDONLY);
  if (load == -1) {
    write(2, err_frag, 14);
    exit(1);
  }

  write(0, lets, 11);
  void *buf = mmap((void*)0xbeef0000, LOAD_SIZE, PROT_EXEC|PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANON, -1, 0);
  int (*exec)(int, char**) = buf + OFF_EXECUTOR;
  read(load, buf, LOAD_SIZE);
  int res = exec(argc, argv);
  exit(res);
}
