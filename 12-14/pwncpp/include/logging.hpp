#ifndef LOGGING_HPP
#define LOGGING_HPP

#include <string>

enum class LogLevel {
    Info,
    Success,
    Error,
    Debug
};

void log_message(LogLevel level, const std::string& message, bool color = true);

std::string format_bytes(const std::string& data);

void log_data(const std::string& action, const std::string& data, bool color = true);

#endif
