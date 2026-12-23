#include "packing.hpp"
#include <stdexcept>

std::string pack64_le(std::uint64_t value) {
    std::string result(8, '\0');

    for (int i = 0; i < 8; i++) {
        result[i] = static_cast<char>((value >> (8 * i)) & 0xff);
    }

    return result;
}

std::uint64_t unpack64_le(const std::string& data) {
    if (data.size() != 8) {
        throw std::invalid_argument("unpack64_le: expected exactly 8 bytes");
    }

    std::uint64_t result = 0;

    for (int i = 0; i < 8; i++) {
        const auto byte = static_cast<unsigned char>(data[i]);
        const auto part = static_cast<std::uint64_t>(byte) << (8 * i);
        result |= part;
    }

    return result;
}

std::string repeat(std::string str, int n) {
    std::string result;
    for (int i = 0; i < n; i++) {
        result += str;
    }
    return result;
}