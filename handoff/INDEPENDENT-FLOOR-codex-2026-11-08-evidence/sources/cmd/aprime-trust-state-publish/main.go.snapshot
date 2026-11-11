// Command aprime-trust-state-publish delivers one current SecurityOperator deny
// event as a root-signed public state bundle with a separate publisher credential.
package main

import (
	"context"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/bootstrap/truststatepublish"
	"time"
)

func main() {
	if len(os.Args) != 2 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-trust-state-publish <publisher-config.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := truststatepublish.Run(ctx, os.Args[1], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
