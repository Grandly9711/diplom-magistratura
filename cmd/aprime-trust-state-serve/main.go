// Command aprime-trust-state-serve exposes only an operator-provisioned public
// stream using separate mTLS transport authority; it cannot sign or advance state.
package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"syscall"

	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-trust-state-serve <config>")
		os.Exit(2)
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	if err := truststatedelivery.Serve(ctx, os.Args[1], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
