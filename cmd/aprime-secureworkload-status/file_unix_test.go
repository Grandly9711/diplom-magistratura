//go:build unix

package main

import (
	"errors"
	"os"
	"path/filepath"
	"syscall"
	"testing"
	"time"
)

func TestProfileAndCredentialReaderRejectsFIFO(t *testing.T) {
	path := filepath.Join(t.TempDir(), "writer.pem")
	if err := syscall.Mkfifo(path, 0600); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { _, err := readRegular(path, 65536); done <- err }()
	select {
	case err := <-done:
		if !errors.Is(err, errProfile) {
			t.Fatalf("FIFO was not rejected as configuration: %v", err)
		}
	case <-time.After(2 * time.Second):
		if f, err := os.OpenFile(path, os.O_RDWR|syscall.O_NONBLOCK, 0); err == nil {
			_ = f.Close()
		}
		t.Fatal("credential reader waited for a FIFO writer")
	}
}
