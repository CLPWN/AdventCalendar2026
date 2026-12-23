#ifndef SCOPED_FD_HPP
#define SCOPED_FD_HPP

#include <cstdio>
#include <unistd.h>

class ScopedFd {
private:
    int fd_;

public:
    explicit ScopedFd(int fd) : fd_(fd) {}

    ScopedFd(ScopedFd&& other) noexcept {
        // otherのFD番号を、自分のfd_へ保存する
        // otherのfd_を-1にする
        fd_ = other.fd_;
        other.fd_ = -1; //デストラクタの責任開放
    }

    ~ScopedFd() {
        // fd_が0以上ならcloseする
        // 失敗したらperrorで表示する
        if (fd_ >= 0) {
            if(close(fd_) == -1) {
                std::perror("close");
            }
        }
    }

    int get() const {
        return fd_;
    }

    bool reset(int new_fd = -1) {
        if (fd_ >= 0 && close(fd_) == -1) {
            std::perror("reset: close");
            fd_ = new_fd;
            return false;
        }
        fd_ = new_fd;
        return true;
    }

    ScopedFd(const ScopedFd&) = delete;
    ScopedFd& operator=(const ScopedFd&) = delete;
};

#endif