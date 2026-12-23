#include "io.hpp"

#include <unistd.h>  // read、write、ssize_t
#include <algorithm> // std::min
#include <cstdio>    // std::perror
#include <iostream>  // std::cout、std::endl
#include <cerrno>

bool read_exact(int fd, char* buffer, std::size_t required_size) {
    size_t index = 0;
    size_t read_size = 0;
    size_t max_size = 2;
    bool success = true;
    while(index < required_size) {
        read_size = std::min(max_size, required_size - index);

        const ssize_t bytes_read = read(fd, buffer+index, read_size);
        if (bytes_read == -1) {
            if (errno == EINTR) {
                continue;
            }
            std::perror("read_exact: read");
            success = false;
            return success;

        } else if (bytes_read == 0) {
            if (index == required_size) {
                return success;
            } else {
                std::cerr << "read_exact: read catch EOF before recieved required size\n";
                success = false;
                return success;
            }
        }
        index += bytes_read;
    }
    return success;
}

bool write_all(int fd, const char* buffer, std::size_t size) {
    size_t index = 0;
    size_t write_size = 0;
    size_t max_size = 2;

    while (index < size) {
        write_size = std::min(max_size, size - index);

        const ssize_t bytes_write = write(fd,buffer+index, write_size);
        if (bytes_write == -1) {
            if (errno == EINTR) {
                continue;
            }
            std::perror("write_all: write");
            return false;
        } else if (bytes_write == 0) {
            std::cerr << "write_all: write returned 0\n";
            return false;
        }
        index += bytes_write;
    }
    return true;
}
