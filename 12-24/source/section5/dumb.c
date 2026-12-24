#include <fcntl.h>
#include <stdlib.h>
#include <unistd.h>
#include <stdio.h>
#define SIZE 0xa000

int main(int argc, char** argv) {
  void *me = &main;
  int fd = open("/tmp/frag", O_WRONLY|O_CREAT, 0755);
  if (fd == -1) {
    fputs("err open", stderr);
    return 1;
  }
  write(fd, me, SIZE);
  close(fd);

  if (argc != 2) {
    fputs("err argc", stderr);
    return 1;
  }
  unsigned long n = strtoul(argv[1], NULL, 10);
  unsigned long s = 0;

  for (unsigned long i = 0; i <= n; i++) {
    s += i;
  }

  printf("%lu\n", s);
  return 0;
}
