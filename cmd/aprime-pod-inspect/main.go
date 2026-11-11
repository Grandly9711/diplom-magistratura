// Command aprime-pod-inspect verifies only the latest signed Pod observation
// against current independent authority. Output is nonterminal factual metadata.
package main

import (
	"context"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/bootstrap/podobservation"
	"time"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-pod-inspect <config.json> <retained.json>")
		os.Exit(2)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := podobservation.RunInspect(ctx, os.Args[1], os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
