#ifndef REMOTE_HPP
#define REMOTE_HPP

#include "scoped_fd.hpp"
#include "tube.hpp"

#include <string>

class Remote : public Tube{
public:
    Remote(const std::string& host, int port);
    ~Remote() noexcept = default;
    void close();

protected:
    void send_raw(const char* data, std::size_t size) override;
    std::string recv_raw(std::size_t max_size) override;
    int recv_fd() const noexcept override;
    void shutdown_send() override;

private:
    ScopedFd socket_{-1};
};

#endif
