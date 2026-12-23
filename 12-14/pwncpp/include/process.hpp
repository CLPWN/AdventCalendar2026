#ifndef PROCESS_HPP
#define PROCESS_HPP

#include "scoped_fd.hpp"
#include "tube.hpp"

#include <cstdio>
#include <unistd.h>
#include <string>

class Process : public Tube {
public:
    Process() = default;
    ~Process() noexcept override;

    Process(const Process&) = delete;
    Process& operator=(const Process&) = delete;
    Process(Process&&) = delete;
    Process& operator=(Process&&) = delete;

    void start(const char* path, char* const argv[]);
    void close_stdin();
    void wait();
    void close();

protected:
    void send_raw(const char* data, std::size_t size) override;
    std::string recv_raw(std::size_t max_size) override;
    int recv_fd() const noexcept override;
    void shutdown_send() override;

private:
    ScopedFd reader_{-1};
    ScopedFd writer_{-1};
    pid_t pid_ = -1;
    bool start_attempted_ = false;
};

#endif
