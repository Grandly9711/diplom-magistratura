// Command aprime-v2-delivery-schedule runs one fixed v2 delivery worker on an
// interval inside its dedicated Docker image.
package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/bootstrap/deliveryschedule"
)

func main() {
	if len(os.Args) < 3 {
		usage()
	}
	delay, err := time.ParseDuration(os.Args[1])
	if err != nil || delay < time.Second {
		usage()
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := deliveryschedule.Run(ctx, delay, os.Args[2:], os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func usage() {
	fmt.Fprintln(os.Stderr, "Использование aprime-v2-delivery-schedule INTERVAL WORKER_ARGS (интервал от 1s)")
	os.Exit(2)
}
