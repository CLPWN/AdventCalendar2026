#include <cstdint>
#include <string>

std::string pack64_le(std::uint64_t value);

std::uint64_t unpack64_le(const std::string& data);

std::string repeat(std::string str, int n);