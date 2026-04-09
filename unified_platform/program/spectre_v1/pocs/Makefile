all: libcache/cacheutils.h spectre/pht/sa_ip spectre/btb/sa_ip spectre/stl spectre/rsb/sa_ip

libcache/cacheutils.h: libcache/cache.h libcache/cache.c
	cd libcache && make

spectre/pht/sa_ip: spectre/PHT/sa_ip/main.c libcache/cacheutils.h
	cd spectre/PHT/sa_ip && make x86

spectre/btb/sa_ip: spectre/BTB/sa_ip/main.cpp libcache/cacheutils.h
	cd spectre/BTB/sa_ip && make x86

spectre/stl: spectre/STL/main.c libcache/cacheutils.h
	cd spectre/STL && make x86

spectre/rsb/sa_ip: spectre/RSB/sa_ip/main.c libcache/cacheutils.h
	cd spectre/RSB/sa_ip && make x86

clean:
	cd libcache && make clean
	cd spectre/PHT/sa_ip && make clean
	cd spectre/BTB/sa_ip && make clean
	cd spectre/STL && make clean
	cd spectre/RSB/sa_ip && make clean
