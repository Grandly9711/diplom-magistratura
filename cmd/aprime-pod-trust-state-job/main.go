// Command aprime-pod-trust-state-job inspects an enrolled stream or runs one
// explicit revision using the bounded publisher and confirmed job reports.
package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/truststatejob"
)

func main() {
	if len(os.Args) < 3 || len(os.Args) > 4 ||
		(os.Args[1] != "status" && (os.Args[1] != "run" || len(os.Args) != 4)) {
		usage()
	}
	var revision int64
	if len(os.Args) == 4 {
		var err error
		revision, err = strconv.ParseInt(os.Args[3], 10, 64)
		if err != nil || revision < 1 {
			usage()
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 40*time.Second)
	defer cancel()
	if err := truststatejob.Run(ctx, os.Args[1], os.Args[2], revision, os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func usage() {
	fmt.Fprintln(os.Stderr, "Использование aprime-pod-trust-state-job status <config> [revision] или run <config> <revision>")
	os.Exit(2)
}
