#ifndef TUBE_HPP
#define TUBE_HPP

#include <cstddef>
#include <stdexcept>
#include <string>

class Tube {
public:
    // EOFと、それ以外の受信失敗を区別する。
    class EOFError : public std::runtime_error {
    public:
        using std::runtime_error::runtime_error;
    };

    virtual ~Tube() noexcept = default;

    Tube(const Tube&) = delete;
    Tube& operator=(const Tube&) = delete;
    Tube(Tube&&) = delete;
    Tube& operator=(Tube&&) = delete;

    void send(const char* data, std::size_t size);
    void send(const std::string& data = "");
    void sendline(const std::string& data = "");
    void recv_exact(char* buffer, std::size_t size);
    std::string recv(std::size_t max_size = 4096);
    std::string recvn(std::size_t size);
    std::string recv_until(const std::string& delimiter);
    std::string recvline();
    void interactive();
    
    void set_debug(bool enabled, bool color = true);

protected:
    Tube() = default;

    virtual void send_raw(const char* data, std::size_t size) = 0;
    virtual std::string recv_raw(std::size_t max_size) = 0;
    virtual int recv_fd() const noexcept = 0;
    virtual void shutdown_send() = 0;
    void clear_recv_buffer();

private:
    std::string recv_buffer_;
    bool debug_enabled_ = false;
    bool debug_color_ = true;

    std::string recv_with_log(std::size_t max_size);
};

#endif
