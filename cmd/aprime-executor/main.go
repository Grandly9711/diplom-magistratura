// aprime-executor runs one exact Create using explicit trusted bootstrap and a
// separate retained request. It does not provision state, enroll or retry work.
package main

import (
	"context"
	"fmt"
	"os"

	"pipeline-tool/internal/aprime/bootstrap/executor"
)

func main() { os.Exit(run()) }
func run() int {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Использование: aprime-executor <bootstrap.json> <request.json>")
		return 2
	}
	result, err := executor.Run(context.Background(), os.Args[1], os.Args[2])
	if executor.WriteResult(os.Stdout, result) != nil {
		return 2
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	return 0
}
