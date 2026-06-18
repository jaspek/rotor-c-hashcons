#ifndef DPRINTF_SHIM_H
#define DPRINTF_SHIM_H
#include <stdio.h>
#include <stdarg.h>
extern int _write(int, const void*, unsigned);
static int dprintf(int fd, const char* fmt, ...) {
  char buf[8192]; va_list ap; int n;
  va_start(ap, fmt); n = vsnprintf(buf, sizeof(buf), fmt, ap); va_end(ap);
  if (n < 0) return n;
  if (n > (int)sizeof(buf)) n = (int)sizeof(buf);
  return _write(fd, buf, n);
}
#endif
