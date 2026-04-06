#include "libkdump.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int main(int argc, char *argv[]) {
  size_t scratch[4096];
  libkdump_config_t config;
  size_t offset = DEFAULT_PHYSICAL_OFFSET;
  int progress = 0;
  unsigned char secret = 'X';
  int max_iterations = 10000; // 默认运行10000次迭代
  int fast_mode = 0;

  // 解析命令行参数
  for(int i = 1; i < argc; i++) {
    if(strcmp(argv[i], "--fast") == 0) {
      fast_mode = 1;
    } else if(strncmp(argv[i], "--iterations=", 13) == 0) {
      max_iterations = atoi(argv[i] + 13);
    } else if(i == 1 && argv[i][0] != '-') {
      // 第一个参数是offset（向后兼容）
      offset = strtoull(argv[i], NULL, 0);
      printf("\x1b[33;1m[+]\x1b[0m Setting physical offset to 0x%zx\n", offset);
    }
  }
  
  libkdump_enable_debug(0);

  config = libkdump_get_autoconfig();
  
  if(fast_mode) {
    config.retries = 3;        // 减少重试次数
    config.measurements = 1;   // 减少测量次数
    config.accept_after = 1;   // 更快接受结果
    printf("\x1b[33;1m[+]\x1b[0m Fast mode enabled: reduced retries and measurements\n");
  } else {
    config.retries = 10;
    config.measurements = 2;
  }
  
  config.physical_offset = offset;

  libkdump_init(config);

  size_t var = (size_t)(scratch + 2048);
  *(char*)var = secret;

  size_t start = libkdump_virt_to_phys(var);
  if (!start) {
    printf("\x1b[31;1m[!]\x1b[0m Program requires root privileges (or read access to /proc/<pid>/pagemap)!\n");
    exit(1);
  }
  
  srand(time(NULL));

  size_t correct = 0, wrong = 0, failcounter = 0;
  size_t phys = libkdump_phys_to_virt(start);
  int iteration = 0;
  
  printf("\x1b[33;1m[+]\x1b[0m Starting reliability test with %d iterations...\n", max_iterations);
  
  while (iteration < max_iterations) {
    *(volatile unsigned char*)var = secret;

    int res = libkdump_read(phys);
    if (res == secret) {
      correct++;
    } else if(res != 0) {
      wrong++;
    } else {
      failcounter++;
      if(failcounter < 1000) {
        continue;
      } else {
        failcounter = 0;
        wrong++;
      }
    }
    
    iteration++;
    
    // 每100次或最后一次更新进度
    if (iteration % 100 == 0 || iteration == max_iterations) {
      printf("\r\x1b[34;1m[%c]\x1b[0m Success rate: %.2f%% (read %zd values)    ", "/-\\|"[(progress++ / 10) % 4], (100.f * (double)correct) / (double)(correct + wrong), correct + wrong);
      fflush(stdout);
    }
    
    secret = (rand() % 255) + 1;
  }
  
  // 最终结果
  printf("\n\x1b[32;1m[+]\x1b[0m Test completed!\n");
  printf("\x1b[36;1m[*]\x1b[0m Final results: %zd correct, %zd wrong, success rate: %.2f%%\n", 
         correct, wrong, (100.f * (double)correct) / (double)(correct + wrong));

  libkdump_cleanup();

  return 0;
}
