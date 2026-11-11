// Command aprime-pod-trust-state-delivery-job inspects scoped jobs or delivers
// one selected v2 deny through the independent consumer and its external floor.
package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	"pipeline-tool/internal/aprime/bootstrap/deliveryjob"
)

func main() {
	if len(os.Args) < 4 || len(os.Args) > 5 ||
		(os.Args[3] != current.Outcome && os.Args[3] != current.Witness) {
		usage()
	}
	switch os.Args[1] {
	case "status":
	case "run":
		if len(os.Args) != 5 {
			usage()
		}
	case "run-next":
		if len(os.Args) != 4 {
			usage()
		}
	default:
		usage()
	}
	var revision int64
	if len(os.Args) == 5 {
		var err error
		revision, err = strconv.ParseInt(os.Args[4], 10, 64)
		if err != nil || revision < 1 {
			usage()
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 40*time.Second)
	defer cancel()
	if err := deliveryjob.Run(ctx, os.Args[1], os.Args[2], os.Args[3], revision, os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func usage() {
	fmt.Fprintln(os.Stderr, "Использование aprime-pod-trust-state-delivery-job status CONFIG PURPOSE [REVISION] или run CONFIG PURPOSE REVISION или run-next CONFIG PURPOSE")
	os.Exit(2)
}
