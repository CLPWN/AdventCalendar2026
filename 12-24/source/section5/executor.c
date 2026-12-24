#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdio.h>
#define OFF_ME 0x449
#define SIZE 0xa000
#define BUF_SIZE 0x20
#define MAX_IDX (0x20 - 1)

int executor(int argc, char** argv) {
  void *me = &executor;
  char file[] = "/tmp/frag";
  char err_open[] = "err open\n";
  char err_argc[] = "err argc\n";
  int fd = open(file, O_WRONLY|O_CREAT, 0644);
  if (fd == -1) {
    write(2, err_open, 10);
    return 1;
  }
  write(fd, me - OFF_ME, SIZE);
  close(fd);

  if (argc != 2) {
    write(2, err_argc, 10);
    return 1;
  }
  unsigned long n = strtoul(argv[1], NULL, 10);
  unsigned long s = 0;
  char fmt[BUF_SIZE] = "";
  int idx = MAX_IDX;

  for (unsigned long i = 0; i <= n; i++) {
    s += i;
  }

  fmt[--idx] = '\n';
  do {
    fmt[--idx] = '0' + (s % 10);
    s /= 10;
  } while (s != 0);
  write(1, &fmt[idx], MAX_IDX - idx);

  return 0;
}

int main(int argc, char** argv) {
  int res = main(argc, argv);
  exit(res);
}

