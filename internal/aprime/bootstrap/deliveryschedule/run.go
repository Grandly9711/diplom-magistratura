// Package deliveryschedule supervises the single worker executable packaged in
// a v2 delivery image. It owns timing and process lifetime.
package deliveryschedule

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os/exec"
	"syscall"
	"time"
)

const (
	workerPath  = "/worker"
	workerLimit = 45 * time.Second
	workerGrace = 5 * time.Second
)

// event is one scheduler diagnostic for a numbered worker invocation. Stage and At locate
// it in time. An optional exit code distinguishes an observed process exit from a stage
// without one, and TimedOut records expiry of the worker limit.
type event struct {
	Stage      string
	Invocation int64
	At         time.Time
	ExitCode   *int `json:",omitempty"`
	TimedOut   bool `json:",omitempty"`
}

// Run starts the image's worker immediately and waits delay after each exit.
// A worker failure gets a fresh invocation at the next interval. Cancellation
// stops scheduling, sends TERM to an active worker and waits for it to exit.
func Run(ctx context.Context, delay time.Duration, args []string, output, diagnostics io.Writer) error {
	if delay < time.Second || len(args) == 0 || output == nil || diagnostics == nil {
		return errors.New("invalid delivery schedule")
	}
	events := json.NewEncoder(diagnostics)
	for invocation := int64(1); ctx.Err() == nil; invocation++ {
		if err := events.Encode(event{Stage: "schedule-started", Invocation: invocation, At: time.Now().UTC()}); err != nil {
			return err
		}
		code, timedOut, err := runWorker(ctx, args, output, diagnostics)
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return fmt.Errorf("start or wait for delivery worker: %w", err)
		}
		stage := "schedule-exited"
		if ctx.Err() != nil {
			stage = "schedule-stopped"
		}
		if err := events.Encode(event{Stage: stage, Invocation: invocation, At: time.Now().UTC(),
			ExitCode: &code, TimedOut: timedOut}); err != nil {
			return err
		}
		select {
		case <-ctx.Done():
			return nil
		case <-time.After(delay):
		}
	}
	return nil
}

func runWorker(ctx context.Context, args []string, output, diagnostics io.Writer) (int, bool, error) {
	ctx, cancel := context.WithTimeout(ctx, workerLimit)
	defer cancel()
	cmd := exec.CommandContext(ctx, workerPath, args...)
	cmd.Stdout, cmd.Stderr = output, diagnostics
	cmd.Cancel = func() error { return cmd.Process.Signal(syscall.SIGTERM) }
	cmd.WaitDelay = workerGrace
	if err := cmd.Run(); cmd.ProcessState == nil {
		return 0, false, err
	}
	return cmd.ProcessState.ExitCode(), errors.Is(ctx.Err(), context.DeadlineExceeded), nil
}
