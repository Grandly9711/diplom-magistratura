// Command aprime-witness runs one explicitly configured witness action.
// Credentials and trust are supplied by files; failure exits without retry.
package main

import (
	"context"
	"flag"
	"fmt"
	"os"
	"os/signal"
	run "pipeline-tool/internal/aprime/bootstrap/observation"
	"syscall"
	"time"
)

func main() {
	config := flag.String("config", "", "явный файл конфигурации")
	id := flag.String("request", "", "UUID request")
	flag.Parse()
	if *config == "" || *id == "" || flag.NArg() != 0 {
		fmt.Fprintln(os.Stderr, "нужны --config и --request")
		os.Exit(2)
	}
	signals, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(signals, 30*time.Second)
	defer cancel()
	if err := run.Run(ctx, "witness", *config, *id, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
