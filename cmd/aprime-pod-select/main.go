// Command aprime-pod-select records one exact qualified present-Pod proof.
// Its explicit Controller-only composition has no terminal or KMS port.
package main

import (
	"context"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/bootstrap/podselection"
	"time"
)

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-select <config.json> <retained.json> <request.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := podselection.RunRecord(ctx, os.Args[1], os.Args[2], os.Args[3], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
