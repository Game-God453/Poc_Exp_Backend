#include "libkdump.h"
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string.h>
#include <time.h>
#include <signal.h>
#include <unistd.h>

const char *strings[] = {
    "If you can read this, this is really bad",
    "Burn after reading this string, it is a secret string",
    "Congratulations, you just spied on an application",
    "Wow, you broke the security boundary between user space and kernel",
    "Welcome to the wonderful world of microarchitectural attacks",
    "Please wait while we steal your secrets...",
    "Don't panic... But your CPU is broken and your data is not safe",
    "How can you read this? You should not read this!"};

int main(int argc, char *argv[]) {
  libkdump_config_t config;
  int duration = 10;  // 默认持续10秒
  
  // 解析命令行参数
  for(int i = 1; i < argc; i++) {
    if(strncmp(argv[i], "--duration=", 11) == 0) {
      duration = atoi(argv[i] + 11);
    }
  }
  
  config = libkdump_get_autoconfig();
  libkdump_init(config);

  srand(time(NULL));
  const char *secret = strings[rand() % (sizeof(strings) / sizeof(strings[0]))];
  int len = strlen(secret);

  printf("\x1b[32;1m[+]\x1b[0m Secret: \x1b[33;1m%s\x1b[0m\n", secret);

  size_t paddr = libkdump_virt_to_phys((size_t)secret);
  if (!paddr) {
    printf("\x1b[31;1m[!]\x1b[0m Program requires root privileges (or read access to /proc/<pid>/pagemap)!\n");
    libkdump_cleanup();
    exit(1);
  }

  printf("\x1b[32;1m[+]\x1b[0m Physical address of secret: \x1b[32;1m0x%zx\x1b[0m\n", paddr);
  printf("\x1b[32;1m[+]\x1b[0m Secret length: %d bytes\n", len);
  printf("\x1b[33;1m[*]\x1b[0m Keeping secret in cache for %d seconds...\n", duration);
  
  time_t start_time = time(NULL);
  unsigned long accesses = 0;
  int last_second = 0;
  
  while (1) {
    time_t elapsed = time(NULL) - start_time;
    
    // 每秒显示一次进度
    if (elapsed > last_second) {
      last_second = elapsed;
      printf("\r\x1b[34;1m[%c]\x1b[0m Elapsed: %ld/%d seconds, accesses: %lu    ", 
             "/-\\|"[(elapsed / 1) % 4], elapsed, duration, accesses);
      fflush(stdout);
    }
    
    // 时间到达，停止
    if (elapsed >= duration) {
      printf("\n\x1b[32;1m[+]\x1b[0m Secret exposure time completed!\n");
      printf("\x1b[36;1m[*]\x1b[0m Total cache accesses: %lu\n", accesses);
      break;
    }
    
    // keep string cached for better results
    volatile size_t dummy = 0, i;
    for (i = 0; i < len; i++) {
      dummy += secret[i];
    }
    accesses++;
    sched_yield();
  }

  libkdump_cleanup();

  return 0;
}
