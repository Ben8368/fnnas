// SPDX-License-Identifier: BSD-3-Clause
/* Path translation for the Umi SDX55M QRTR TFTP server. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/openat2.h>
#include <stddef.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#include "translate.h"

#define MODEM_FILES "/usr/lib/firmware/qcom/sdx55m/tftp"
#define MODEM_RUNTIME "/run/umi-modem-tftp"

int sanitize_path(const char *path)
{
	const char *p = path;

	if (*p++ != '/')
		return -1;
	for (;;) {
		size_t len = strcspn(p, "/");

		if (!len || (len == 1 && p[0] == '.') ||
		    (len == 2 && p[0] == '.' && p[1] == '.'))
			return -1;
		if (!p[len])
			return 0;
		p += len + 1;
	}
}

static int open_file(const char *directory, const char *name, int flags)
{
	struct open_how how = {
		.flags = flags | O_CLOEXEC | O_NONBLOCK,
		.mode = (flags & O_CREAT) ? 0600 : 0,
		.resolve = RESOLVE_BENEATH | RESOLVE_NO_SYMLINKS | RESOLVE_NO_XDEV,
	};
	struct stat st;
	int base = open(directory, O_PATH | O_DIRECTORY | O_CLOEXEC);
	int fd, error;

	if (base < 0)
		return -1;
	fd = syscall(SYS_openat2, base, name, &how, sizeof(how));
	error = errno;
	close(base);
	if (fd < 0) {
		errno = error;
		return -1;
	}
	if (fstat(fd, &st) < 0 || !S_ISREG(st.st_mode)) {
		close(fd);
		errno = EACCES;
		return -1;
	}
	return fd;
}

int translate_open(const char *path, int flags)
{
	static const char *prefixes[] = {
		"/readonly/firmware/image/", "/readonly/firmware/",
		"/readonly/vendor/firmware_mnt/image/", "/readonly/vendor/firmware/",
	};
	static const char write_prefix[] = "/readwrite/";
	const char *name;
	size_t i;

	if (sanitize_path(path) < 0)
		goto denied;
	if (!strncmp(path, write_prefix, sizeof(write_prefix) - 1)) {
		name = path + sizeof(write_prefix) - 1;
		if (!strcmp(name, "mcfg.tmp")) {
			if (flags == (O_WRONLY | O_CREAT))
				return open_file(MODEM_RUNTIME, name, flags | O_TRUNC);
			if (flags == O_RDONLY)
				return open_file(MODEM_RUNTIME, name, flags);
		}
		goto denied;
	}
	if (flags != O_RDONLY)
		goto denied;
	for (i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++) {
		size_t len = strlen(prefixes[i]);

		if (strncmp(path, prefixes[i], len))
			continue;
		name = path + len;
		if (!strncmp(name, "modem_pr/", 9) ||
		    !strcmp(name, "server_check.txt"))
			return open_file(MODEM_FILES, name, O_RDONLY);
	}
denied:
	errno = EACCES;
	return -1;
}
