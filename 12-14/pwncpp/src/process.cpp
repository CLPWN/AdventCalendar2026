#include "process.hpp"
#include "io.hpp"

#include <sys/wait.h>
#include <cerrno>
#include <iostream>
#include <stdexcept>
#include <string>

void Process::start(const char* path, char* const argv[]) {
    if (start_attempted_) {
        throw std::runtime_error("Process::start: start is attempted");
    }
    start_attempted_ = true;

    int to_child[2];
    int from_child[2];

    if (pipe(to_child) == -1) {
        std::perror("process to_child: pipe");
        throw std::runtime_error("Process::start: pipe failed");
    }
    if (pipe(from_child) == -1) {
        std::perror("process to_child: pipe");

        ScopedFd cleanup_read(to_child[0]);
        ScopedFd cleanup_write(to_child[1]);
        throw std::runtime_error("Process::start: pipe failed");
    }

    pid_ = fork();
    if (pid_ == -1) {
        std::perror("fork");

        ScopedFd cleanup_to_read(to_child[0]);
        ScopedFd cleanup_to_write(to_child[1]);
        ScopedFd cleanup_from_read(from_child[0]);
        ScopedFd cleanup_from_write(from_child[1]);
        throw std::runtime_error("Process::start: fork failed");
    }

    if (pid_ == 0) {
        if (::close(to_child[1]) == -1) {
            std::perror("child");
            _exit(1);
        }
        if (::close(from_child[0]) == -1) {
            std::perror("child");
            _exit(1);
        }

        if (dup2(to_child[0], STDIN_FILENO) == -1) {
            std::perror("dup2");
            _exit(1);
        }
        if (dup2(from_child[1], STDOUT_FILENO) == -1) {
            std::perror("dup2");
            _exit(1);
        }
        if (::close(to_child[0]) == -1) {
            std::perror("close");
            _exit(1);
        }
        if (::close(from_child[1]) == -1) {
            std::perror("close");
            _exit(1);
        }

        execv(path, argv);
        std::perror("execv");
        _exit(1);
    }

    //親

    ScopedFd unused_read(to_child[0]);
    ScopedFd unused_write(from_child[1]);

    bool read_bool = unused_read.reset();
    bool write_bool = unused_write.reset();

    if (!read_bool || !write_bool) {
        // 親の通信FDを閉じ、子の回収を試みてから例外を投げる
        ScopedFd cleanup_read(from_child[0]);
        ScopedFd cleanup_write(to_child[1]);
        throw std::runtime_error("Process::start: close failed");
    }

    read_bool = reader_.reset(from_child[0]);
    write_bool = writer_.reset(to_child[1]);

    if (!read_bool || !write_bool) {
        // closeの失敗として、例外を投げる
        throw std::runtime_error("Process::start: close failed");
    }

    return;
}

Process::~Process() noexcept {
    writer_.reset();
    reader_.reset();

    if (pid_ > 0) {
        try {
            wait();
        } catch (const std::exception& e) {
            std::fprintf(stderr, "Process::~Process: %s\n", e.what());
        }
    }
}

void Process::send_raw(const char* data, std::size_t size) {
    if (!write_all(writer_.get(), data, size)) {
        throw std::runtime_error("Process::send: write_all failed");
    }
    return;
}

std::string Process::recv_raw(std::size_t max_size) {
    if (max_size == 0) {
        return {};
    }
    std::string buf(max_size, '\0');

    while(true) {
        ssize_t bytes_read = ::read(reader_.get(), buf.data(), max_size);

        if (bytes_read == -1) {
            if (errno == EINTR) {
                continue;
            }
            throw std::runtime_error("Process::recv: read failed");
        } else if (bytes_read == 0) {
            throw EOFError("Process::recv: EOF");
        } else {
            buf.resize(static_cast<std::size_t>(bytes_read));
            return buf;
        }
    }
}

int Process::recv_fd() const noexcept {
    return reader_.get();
}

void Process::shutdown_send() {
    close_stdin();
}

void Process::close_stdin() {
    if (!writer_.reset()) {
        throw std::runtime_error("Process::close_stdin: reset failed");
    }
    return;
}

void Process::wait() {
    if (pid_ <= 0) {
        throw std::runtime_error("Process::wait: no child to wait for");
    }

    int status = 0;
    while (true) {
        const pid_t tmp = waitpid(pid_, &status, 0);
        if (tmp == -1) {
            if (errno == EINTR) {
                continue;
            }
            if (errno == ECHILD) {
                pid_ = -1;
            }
            std::perror("Process::wait: waitpid");
            throw std::runtime_error("Process::wait: waitpid failed");
        }

        pid_ = -1;
        return;
    }
}

void Process::close() {
    clear_recv_buffer();

    const bool writer_ok = writer_.reset();
    const bool reader_ok = reader_.reset();

    wait();

    if (!writer_ok || !reader_ok) {
        throw std::runtime_error("Process::close: close failed");
    }
}
