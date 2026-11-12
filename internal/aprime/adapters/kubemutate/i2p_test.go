package kubemutate

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/base32"
	"encoding/base64"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/kubesession"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// This localhost fixture checks the actual SAM adapter and TLS handshake on the
// same path as the qualified Create. The independent fence stub records when
// use was burned relative to the HTTP write.
func serveI2PCreate(listener *net.TCPListener, server *tls.Config, name, destination string, body []byte, gate *torGate, wantPOST bool) error {
	open := func() (net.Conn, *bufio.Reader, error) {
		conn, err := listener.AcceptTCP()
		if err != nil {
			return nil, nil, err
		}
		_ = conn.SetDeadline(time.Now().Add(3 * time.Second))
		r := bufio.NewReader(conn)
		line, err := r.ReadString('\n')
		if err != nil || line != "HELLO VERSION MIN=3.1 MAX=3.1\n" {
			_ = conn.Close()
			return nil, nil, fmt.Errorf("unexpected SAM HELLO: %q %v", line, err)
		}
		if _, err = io.WriteString(conn, "HELLO REPLY RESULT=OK VERSION=3.1\n"); err != nil {
			_ = conn.Close()
			return nil, nil, err
		}
		return conn, r, nil
	}
	control, controlReader, err := open()
	if err != nil {
		return err
	}
	defer control.Close()
	line, err := controlReader.ReadString('\n')
	id, ok := strings.CutPrefix(line, "SESSION CREATE STYLE=STREAM ID=")
	id, okEnd := strings.CutSuffix(id, " DESTINATION=TRANSIENT\n")
	if err != nil || !ok || !okEnd || id == "" {
		return fmt.Errorf("unexpected SAM session: %q %v", line, err)
	}
	if _, err = io.WriteString(control, "SESSION STATUS RESULT=OK\n"); err != nil {
		return err
	}
	raw, streamReader, err := open()
	if err != nil {
		return err
	}
	defer raw.Close()
	line, err = streamReader.ReadString('\n')
	if err != nil || line != "STREAM CONNECT ID="+id+" DESTINATION="+destination+" SILENT=false\n" || gate.burns.Load() != 0 {
		return fmt.Errorf("wrong SAM destination, session or burn ordering: %v", err)
	}
	if _, err = io.WriteString(raw, "STREAM STATUS RESULT=OK\n"); err != nil {
		return err
	}
	peer := tls.Server(raw, server)
	if err = peer.Handshake(); err != nil {
		return err
	}
	req, err := http.ReadRequest(bufio.NewReader(peer))
	if !wantPOST {
		if err != io.EOF {
			return fmt.Errorf("post-TLS refusal did not close before HTTP: %v", err)
		}
		return nil
	}
	if err != nil {
		return err
	}
	defer req.Body.Close()
	got, err := io.ReadAll(req.Body)
	if err != nil || req.Method != http.MethodPost || req.Host != name ||
		req.URL.RequestURI() != "/apis/apps/v1/namespaces/aprime-pod-v2/deployments?fieldManager=a-prime-executor" ||
		!bytes.Equal(got, body) || gate.burns.Load() != 1 {
		return fmt.Errorf("unexpected protected POST or missing burn: %v", err)
	}
	if _, err = io.WriteString(peer, "HTTP/1.1 201 Created\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"); err != nil {
		return err
	}
	// Keep the SAM session open until the client closes the authenticated stream.
	if _, err = controlReader.ReadByte(); err != io.EOF {
		return fmt.Errorf("SAM session not released: %v", err)
	}
	return nil
}

func TestI2PQualifiedCreateAfterTLSRecheck(t *testing.T) {
	body, err := os.ReadFile("../executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	raw := make([]byte, 391)
	copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
	destination := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").EncodeToString(raw)
	hash := sha256.Sum256(raw)
	name := strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(hash[:])) + ".b32.i2p"

	for _, mode := range []string{"created", "continuity refused", "policy changed"} {
		t.Run(mode, func(t *testing.T) {
			listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
			if err != nil {
				t.Fatal(err)
			}
			defer listener.Close()
			_ = listener.SetDeadline(time.Now().Add(3 * time.Second))
			sam := listener.Addr().String()
			opts, peer, credential, now := torPKI(t, name)
			opts.ServerName = name
			ca, err := os.ReadFile(opts.CAFile)
			if err != nil {
				t.Fatal(err)
			}
			session := torSession(opts, credential)
			session.Profile = string(plan.I2PDestinationTLS)
			session.EndpointDigest = digest([]byte(strings.Join([]string{"aprime/i2p-destination-route/v1", "3.1", sam, destination, name, opts.LeafSPKIDigest}, "\n")))
			captured, err := kubesession.CaptureI2PDestination("https://"+name, sam, destination, opts, digest(ca), session)
			if err != nil {
				t.Fatal(err)
			}
			desc := captured.Describe()
			if desc.Session != session || desc.CADigest != digest(ca) || desc.ServerName != name ||
				now.Before(desc.NotBefore) || !now.Before(desc.NotAfter) {
				t.Fatalf("wrong captured policy metadata: %+v", desc)
			}
			if _, err = NewCaptured(captured); err == nil {
				t.Fatal("I2P capture was accepted for a direct dial")
			}
			work := torWork(body, session, "aprime-pod-v2")
			ledger := &torLedger{now: now, snapshot: executor.Snapshot{
				Marker: work.Marker, Command: work.Command, GateStage: app.GateOpen, GuardDecision: "allow",
				CurrentGeneration: work.Command.Generation, CurrentRosterVersion: 1, CurrentClusterGeneration: 1,
				CurrentWorker: "worker", CurrentEpoch: 1, ProfileRef: "profile", QualificationRef: "qualification",
				UseState: app.DispatchUnused, LeaseUntil: now.Add(time.Minute), GuardNotAfter: now.Add(time.Minute), SessionNotAfter: now.Add(time.Minute),
			}}
			var checks atomic.Int32
			adapter, err := NewI2PDestinationTLS(captured, torAuthority(func(_ context.Context, wire executor.Wire) error {
				count := checks.Add(1)
				if wire.Session != session || !bytes.Equal(wire.Body, body) || (mode == "policy changed" && count == 2) {
					return ErrSend
				}
				return nil
			}))
			if err != nil {
				t.Fatal(err)
			}
			gate := &torGate{}
			if mode == "continuity refused" {
				gate.err = executor.ErrDispatchRecovery
			}
			pep, err := executor.NewI2PDestinationTLS(ledger, torChecks{}, adapter, gate)
			if err != nil {
				t.Fatal(err)
			}
			done := make(chan error, 1)
			go func() { done <- serveI2PCreate(listener, peer, name, destination, body, gate, mode == "created") }()
			ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
			defer cancel()
			result, err := pep.Execute(ctx, work)
			if !result.UseCommitted || gate.burns.Load() != 1 {
				t.Fatalf("I2P bypassed the use boundary: %+v %v", result, err)
			}
			switch mode {
			case "created":
				if err != nil || result.Response.StatusCode != 201 || result.Response.BodyDigest != digest([]byte("{}")) || checks.Load() != 2 {
					t.Fatalf("I2P Create receipt: %+v %v", result, err)
				}
			case "continuity refused":
				if !errors.Is(err, executor.ErrDispatchRecovery) || result.Response.StatusCode != 0 || checks.Load() != 1 {
					t.Fatalf("continuity refusal: %+v %v", result, err)
				}
			case "policy changed":
				if !errors.Is(err, ErrSend) || result.Response.StatusCode != 0 || checks.Load() != 2 {
					t.Fatalf("policy refusal: %+v %v", result, err)
				}
			}
			if err := <-done; err != nil {
				t.Fatal(err)
			}
			if _, err = pep.Execute(ctx, work); !errors.Is(err, executor.ErrConsumed) || gate.burns.Load() != 1 {
				t.Fatalf("I2P work replayed: %v", err)
			}
		})
	}
}
