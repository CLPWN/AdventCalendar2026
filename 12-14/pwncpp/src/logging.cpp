#include "logging.hpp"

#include <algorithm>
#include <iomanip>
#include <iostream>
#include <sstream>

void log_message(LogLevel level, const std::string& message, bool color) {
    const char* prefix = "[*]";
    const char* color_code = "\x1b[36m";

    switch (level) {
    case LogLevel::Info:
        break;
    case LogLevel::Success:
        prefix = "[+]";
        color_code = "\x1b[32m";
        break;
    case LogLevel::Error:
        prefix = "[-]";
        color_code = "\x1b[31m";
        break;
    case LogLevel::Debug:
        prefix = "[DEBUG]";
        color_code = "\x1b[1;31m";
        break;
    }

    if (color) {
        std::cerr << color_code;
    }
    std::cerr << prefix;
    if (color) {
        std::cerr << "\x1b[0m";
    }
    std::cerr << ' ' << message << '\n';
}

std::string format_bytes(const std::string& data) {
    constexpr char hex_digits[] = "0123456789abcdef";
    std::string result;
    result.reserve(data.size());

    for (unsigned char byte : data) {
        switch (byte) {
        case '\n':
            result += "\\n";
            break;
        case '\r':
            result += "\\r";
            break;
        case '\t':
            result += "\\t";
            break;
        case '\\':
            result += "\\\\";
            break;
        case '"':
            result += "\\\"";
            break;
        default:
            if (byte >= 0x20 && byte <= 0x7e) {
                result += static_cast<char>(byte);
            } else {
                result += "\\x";
                result += hex_digits[byte >> 4];
                result += hex_digits[byte & 0x0f];
            }
            break;
        }
    }
    return result;
}

void log_data(const std::string& action, const std::string& data, bool color) {
    std::ostringstream heading;
    heading << action << " 0x" << std::hex << data.size() << " bytes:";
    log_message(LogLevel::Debug, heading.str(), color);

    const bool is_text = std::all_of(data.begin(), data.end(), [](unsigned char byte) {
        return (byte >= 0x20 && byte <= 0x7e)
            || byte == '\n' || byte == '\r' || byte == '\t';
    });

    if (is_text) {
        if (data.empty()) {
            std::cerr << "    b\"\"\n";
        }
        std::size_t start = 0;
        while (start < data.size()) {
            std::size_t end = start;
            while (end < data.size() && data[end] != '\n' && data[end] != '\r') {
                ++end;
            }
            if (end < data.size()) {
                if (data[end] == '\r' && end + 1 < data.size() && data[end + 1] == '\n') {
                    end += 2;
                } else {
                    ++end;
                }
            }
            std::cerr << "    b\"" << format_bytes(data.substr(start, end - start)) << "\"\n";
            start = end;
        }
        return;
    }

    constexpr std::size_t row_size = 16;
    for (std::size_t offset = 0; offset < data.size();) {
        const std::size_t count = std::min(row_size, data.size() - offset);
        std::ostringstream row;
        row << "    " << std::hex << std::setfill('0') << std::setw(8) << offset << "  ";

        for (std::size_t i = 0; i < row_size; ++i) {
            if (i == 8) {
                row << ' ';
            }
            if (i < count) {
                row << std::setw(2)
                    << static_cast<unsigned int>(static_cast<unsigned char>(data[offset + i]));
            } else {
                row << "  ";
            }
            row << ' ';
        }

        row << " |";
        for (std::size_t i = 0; i < count; ++i) {
            const auto byte = static_cast<unsigned char>(data[offset + i]);
            row << (byte >= 0x20 && byte <= 0x7e ? static_cast<char>(byte) : '.');
        }
        row << "|\n";
        std::cerr << row.str();
        offset += count;
    }
}
