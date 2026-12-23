#include "tube.hpp"
#include "logging.hpp"

#include <poll.h>
#include <unistd.h>
#include <algorithm> // std::min
#include <cerrno>
#include <cstring>   // std::memcpy
#include <iostream>
#include <stdexcept>

namespace {

void write_stdout(const std::string& data) {
    std::cout.write(data.data(), static_cast<std::streamsize>(data.size()));
    std::cout.flush();
    if (!std::cout) {
        throw std::runtime_error("Tube::interactive: stdout write failed");
    }
}

} // namespace

void Tube::send(const char* data, std::size_t size) {
    if (size == 0) {
        return;
    }
    send_raw(data, size);
    if (debug_enabled_) {
        log_data("Sent", std::string(data, size), debug_color_);
    }
}

void Tube::send(const std::string& data) {
    send(data.data(), data.size());
}

void Tube::sendline(const std::string& data) {
    send(data + "\n");
}

void Tube::recv_exact(char* buffer, std::size_t size) {
    std::size_t received = 0;

    while (received < size) {
        const std::string chunk = recv(size - received);
        std::memcpy(buffer + received, chunk.data(), chunk.size());

        received += chunk.size();
    }
}

std::string Tube::recv(std::size_t max_size) {
    if (max_size == 0) {
        return {};
    }

    if (recv_buffer_.empty()) {
        return recv_with_log(max_size);
    }

    const std::size_t count = std::min(max_size, recv_buffer_.size());

    std::string result = recv_buffer_.substr(0, count);
    recv_buffer_.erase(0, count);

    return result;
}

std::string Tube::recvn(std::size_t size) {
    std::string buf(size, '\0');

    recv_exact(buf.data(), buf.size());
    return buf;
}

std::string Tube::recv_until(const std::string& delimiter) {
    if (delimiter.empty()) {
        throw std::runtime_error(
            "Tube::recv_until: empty delimiter");
    }

    while (true) {
        const std::size_t pos = recv_buffer_.find(delimiter);

        if (pos != std::string::npos) {
            const std::size_t count = pos + delimiter.size();

            std::string result = recv_buffer_.substr(0, count);
            recv_buffer_.erase(0, count);

            return result;
        }

        recv_buffer_ += recv_with_log(4096);
    }
}

std::string Tube::recvline() {
    return recv_until("\n");
}

void Tube::interactive() {
    const int target_fd = recv_fd();
    if (target_fd < 0) {
        throw std::runtime_error("Tube::interactive: connection is not open");
    }

    // recv_untilなどが先読みした部分は、OSの待機より先に表示する。
    if (!recv_buffer_.empty()) {
        write_stdout(recv_buffer_);
        recv_buffer_.clear();
    }

    bool input_open = true;
    while (true) {
        pollfd fds[] = {
            {target_fd, POLLIN, 0},
            {input_open ? STDIN_FILENO : -1, POLLIN, 0}
        };

        if (::poll(fds, 2, -1) == -1) {
            if (errno == EINTR) {
                continue;
            }
            throw std::runtime_error("Tube::interactive: poll failed");
        }

        if ((fds[0].revents | fds[1].revents) & POLLNVAL) {
            throw std::runtime_error("Tube::interactive: invalid fd");
        }

        // HUPでも未読データが残るため、EOFになるまで読み取る。
        // 出力を先に処理し、接続先がEOFなら入力待ちをせず戻る。
        if (fds[0].revents & (POLLIN | POLLHUP | POLLERR)) {
            std::string data;
            try {
                data = recv(4096);
            } catch (const EOFError&) {
                return;
            }
            write_stdout(data);
        }

        if (fds[1].revents & (POLLIN | POLLHUP | POLLERR)) {
            char input[4096];
            const ssize_t count = ::read(STDIN_FILENO, input, sizeof(input));
            if (count == -1) {
                if (errno == EINTR) {
                    continue;
                }
                throw std::runtime_error("Tube::interactive: stdin read failed");
            }

            if (count == 0) {
                // Ctrl+Dやリダイレクトの終端。相手の残りの出力は読む。
                shutdown_send();
                input_open = false;
            } else {
                send(input, static_cast<std::size_t>(count));
            }
        }
    }
}

void Tube::set_debug(bool enabled, bool color) {
    debug_enabled_ = enabled;
    debug_color_ = color;
}

std::string Tube::recv_with_log(std::size_t max_size) {
    if (max_size == 0) {
        return {};
    }

    std::string data = recv_raw(max_size);
    if (debug_enabled_ && !data.empty()) {
        log_data("Received", data, debug_color_);
    }
    return data;
}

void Tube::clear_recv_buffer() {
    recv_buffer_.clear();
}
