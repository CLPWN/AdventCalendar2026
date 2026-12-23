#include "remote.hpp"

#include <netdb.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <cerrno>
#include <memory>
#include <stdexcept>
#include <string>

Remote::Remote(const std::string& host, int port) {
    if (host.empty()) {
        throw std::invalid_argument("Remote: host is empty");
    }
    if (port < 1 || port > 65535) {
        throw std::invalid_argument("Remote: port must be 1..65535");
    }

    // TCPの接続先候補を取得する。
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_protocol = IPPROTO_TCP;

    addrinfo* raw = nullptr;
    const std::string service = std::to_string(port);
    const int result =
        ::getaddrinfo(host.c_str(), service.c_str(), &hints, &raw);

    if (result != 0) {
        throw std::runtime_error(
            std::string("Remote: getaddrinfo failed: ")
            + ::gai_strerror(result));
    }

    // 接続先リストの解放を担当させる。
    std::unique_ptr<addrinfo, decltype(&::freeaddrinfo)> addresses(raw, &::freeaddrinfo);

    for (addrinfo* p = addresses.get(); p != nullptr; p = p->ai_next) {
        const int fd = ::socket(p->ai_family, p->ai_socktype, p->ai_protocol);

        if (fd == -1) {
            continue;
        }

        // この時点から、FDの所有者をsocket_にする。
        if (!socket_.reset(fd)) {
            throw std::runtime_error("Remote: close failed");
        }

        if (::connect(socket_.get(), p->ai_addr, p->ai_addrlen) == 0) {
            return; // 接続済みFDを保持して構築完了。
        }

        // 失敗したFDを閉じ、次の候補へ進む。
        if (!socket_.reset()) {
            throw std::runtime_error("Remote: close failed");
        }
    }

    throw std::runtime_error("Remote: all connection attempts failed");
}

void Remote::send_raw(const char* data, std::size_t size) {
    std::size_t sent = 0;

    while (sent < size) {
        const ssize_t bytes_sent = ::send(socket_.get(), data + sent, size - sent, MSG_NOSIGNAL);

        if (bytes_sent == -1) {
            if (errno == EINTR) {
                continue;
            }
            throw std::runtime_error("Remote::send_raw: send failed");
        }
        if (bytes_sent == 0) {
            throw std::runtime_error("Remote::send_raw: send returned 0");
        }

        sent += static_cast<std::size_t>(bytes_sent);
    }
}

std::string Remote::recv_raw(std::size_t max_size) {
    if (max_size == 0) {
        return {};
    }
    std::string buffer(max_size, '\0');

    while (true) {
        const ssize_t bytes_received = ::recv(socket_.get(), buffer.data(), max_size, 0);

        if (bytes_received == -1) {
            if (errno == EINTR) {
                continue;
            }
            throw std::runtime_error("Remote::recv_raw: recv failed");
        }
        if (bytes_received == 0) {
            throw EOFError("Remote::recv_raw: EOF");
        }

        buffer.resize(static_cast<std::size_t>(bytes_received));
        return buffer;
    }
}

int Remote::recv_fd() const noexcept {
    return socket_.get();
}

void Remote::shutdown_send() {
    while (::shutdown(socket_.get(), SHUT_WR) == -1) {
        if (errno == EINTR) {
            continue;
        }
        throw std::runtime_error("Remote::shutdown_send: shutdown failed");
    }
}

void Remote::close() {
    clear_recv_buffer();

    if (!socket_.reset()) {
        throw std::runtime_error("Remote::close: close failed");
    }
}
