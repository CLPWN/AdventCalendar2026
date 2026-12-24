#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

int main(int argc, char *argv[]) {
    // systemd のログ (journalctl) に printf の内容がすぐ出るようにする
    setvbuf(stdout, NULL, _IOLBF, 0);

    // 引数でデバイスパスが渡されればそれを使い、なければ /dev/ttyACM0 を使う
    const char *path = (argc > 1) ? argv[1] : "/dev/ttyACM0";
    char *cmd_argv[] = {"/mnt/c/Windows/System32/cmd.exe", "/c", "start", "", "https://eelslap.com/", NULL};

    // これから操作したいファイルを開く（失敗したらループせず即終了）
    int fd = open(path, O_RDONLY);
    if (fd == -1) {
        perror("open");
        return 1;
    }

    char buf[64];
    // ファイルからのデータを読み込む
    // 63バイトにしているのは、後で文字列の終わりを示す'\0'を書き込むため
    while (1) {
        ssize_t n = read(fd, buf, sizeof(buf) - 1);

        if (n > 0) {
            // C言語が使える文字列として読み込んだデータの末尾に終端文字を付ける
            buf[n] = '\0';
            // 末尾の改行文字を見つけ'\0'に置き換える
            buf[strcspn(buf, "\r\n")] = '\0';

            // bufの中身に"PUSH"が含まれていたら成功、そうでないなら別の合図と表示
            if (strstr(buf, "PUSH") != NULL) {
                printf("成功\n");
                // 現在のプログラム(親プロセス)を丸ごとコピーして、もう1つ同じプログラムを生み出す(子プロセス)
                pid_t pid = fork();
                if (pid == -1) {
                    perror("fork");
                // fork()の戻り値が0の時、子プロセスが生成できたことを意味する
                // 子プロセス自身をcmd.exeに変え、指定したURLをブラウザで開く
                } else if (pid == 0) {
                    execvp(cmd_argv[0], cmd_argv);
                    perror("execvp");
                    _exit(1);
                } else if (pid > 0) {
                    waitpid(pid, NULL, 0);
                }
            } else {
                printf("別の合図\n");
            }
        // 入力の終わり（USBが抜かれたなど）
        } else if (n == 0) {
            printf("EOF\n");
            break;
        // 読み取りエラー（切断時など）
        } else if (n == -1) {
            perror("read");
            break;
        }
    }

    close(fd);
    return 0;
}