#ifndef IO_HPP
#define IO_HPP

#include <cstddef>

// 指定量を受信できればtrue。途中EOFやエラーはfalse。
// fdは借用。呼び出し元が十分な保存先を用意する。
bool read_exact(int fd, char* buffer, std::size_t required_size);

// 全量送信できればtrue。送信エラーや進捗0はfalse。
// fdは借用。呼び出し元がsizeバイト分のデータを用意する。
bool write_all(int fd, const char* buffer, std::size_t size);

#endif