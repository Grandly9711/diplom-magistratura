// Command negnu provides the independent NeGNU SHUE observer for Argo CD.
// Authority, witness and consumer use separate entry points and key files.
// Only the observer connects to Kubernetes. It cannot deploy a workload.
package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	app "pipeline-tool/internal/aprime/application/argoverify"
	"pipeline-tool/internal/aprime/application/signature"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

const (
	approvalType = "application/vnd.negnu.shue.release.v1+json"
	reportType   = "application/vnd.negnu.shue.observation.v1+json"
	limit        = 128 << 10
)

var rejected = errors.New("NeGNU SHUE: verification refused")

// trust is operator-controlled. Neither Git, the CR nor a DSSE key hint
// selects the cluster, release authority or witness public key.
type trust struct {
	Target                                       app.Target
	ReleasePublicKey, WitnessPublicKey, Approval string
}

type approval struct {
	Target               app.Target
	IssuedAt, ValidUntil time.Time
}

func read(path string, dst any) error {
	b, err := secureprofile.Read(path, limit)
	if err != nil || strictjson.Decode(b, dst, limit) != nil {
		return rejected
	}
	return nil
}

// key reads a single Ed25519 key. Private keys use PKCS#8, public keys SPKI.
func key(path string, private bool) ([]byte, error) {
	raw, err := secureprofile.Read(path, 16<<10)
	if err != nil {
		return nil, rejected
	}
	block, rest := pem.Decode(raw)
	if block == nil || len(bytes.TrimSpace(rest)) != 0 || len(block.Headers) > 0 {
		return nil, rejected
	}
	if private && block.Type == "PRIVATE KEY" {
		v, err := x509.ParsePKCS8PrivateKey(block.Bytes)
		if k, ok := v.(ed25519.PrivateKey); ok && err == nil {
			return k, nil
		}
	}
	if !private && block.Type == "PUBLIC KEY" {
		v, err := x509.ParsePKIXPublicKey(block.Bytes)
		if k, ok := v.(ed25519.PublicKey); ok && err == nil {
			return k, nil
		}
	}
	return nil, rejected
}

func sign(ctx context.Context, kind string, v any, k ed25519.PrivateKey) ([]byte, error) {
	b, err := json.Marshal(v)
	if err != nil {
		return nil, rejected
	}
	return dsse.Sign(ctx, kind, b, releasecrypto.Digest(k.Public().(ed25519.PublicKey)), k)
}

// authenticate verifies exact bytes before decoding. The frame digest is a
// consistency check. Authority comes from the external key and target binding.
func authenticate(ctx context.Context, wire []byte, kind string, pub []byte, dst any) error {
	frame, err := dsse.DecodeFrame(wire)
	if err != nil || len(frame.Signatures) != 1 {
		return rejected
	}
	v, err := (dsse.Backend{}).Verify(ctx, wire, signature.Expected{PayloadType: kind, PublicKey: pub, Digest: releasecrypto.Digest(frame.Payload)})
	if err != nil || strictjson.Decode(v.Payload, dst, limit) != nil {
		return rejected
	}
	return nil
}

// evidence binds the observation to one exact approval envelope.
// Reissuing the same target cannot revive a previous observation.
type evidence struct {
	ApprovalDigest string
	Observation    app.Report
}

type authorization struct {
	witness       ed25519.PublicKey
	issued, until time.Time
	digest        string
}

// authorize checks the current externally delivered approval at every use.
// The observer never receives the release signing key.
func authorize(ctx context.Context, t trust, now time.Time) (authorization, error) {
	var a approval
	issuer, err1 := key(t.ReleasePublicKey, false)
	witness, err2 := key(t.WitnessPublicKey, false)
	raw, err3 := secureprofile.Read(t.Approval, limit)
	if err1 != nil || err2 != nil || err3 != nil || bytes.Equal(issuer, witness) || !t.Target.Valid() ||
		authenticate(ctx, raw, approvalType, issuer, &a) != nil || a.Target != t.Target || a.IssuedAt.IsZero() || now.Before(a.IssuedAt) || !now.Before(a.ValidUntil) || a.ValidUntil.After(a.IssuedAt.Add(24*time.Hour)) {
		return authorization{}, rejected
	}
	return authorization{witness, a.IssuedAt, a.ValidUntil, releasecrypto.Digest(bytes.TrimSpace(raw))}, nil
}

// verify accepts only a fresh signed report for a separately obtained CR
// identity. It never reads the observer's private key or API credential.
func verify(ctx context.Context, t trust, wire []byte, uid string, generation int64, now time.Time) (app.Report, error) {
	a, err := authorize(ctx, t, now)
	var signed evidence
	if err != nil || authenticate(ctx, wire, reportType, a.witness, &signed) != nil || signed.ApprovalDigest != a.digest {
		return app.Report{}, rejected
	}
	r := signed.Observation
	if r.ObservedAt.Before(a.issued) || r.ValidUntil.After(a.until) || r.Check(t.Target, uid, generation, now) != nil {
		return app.Report{}, rejected
	}
	return r, nil
}

func usage(w io.Writer) {
	fmt.Fprintln(w, "NeGNU SHUE · Service Hosting and Unified Execution")
	fmt.Fprintln(w, "negnu approve TARGET.json RELEASE_PRIVATE.pem [--audit PROFILE]\nnegnu once OBSERVER.json\nnegnu watch OBSERVER.json\nnegnu verify TRUST.json REPORT.dsse UID GENERATION [--audit PROFILE [TRACE]]\nnegnu audit-append PROFILE EVENT.json\nnegnu audit-check PROFILE [CHECKPOINT.json]\nnegnu audit-history PROFILE\nnegnu audit-query PROFILE < FILTER.json\nnegnu audit-export PROFILE")
}

func run(ctx context.Context, args []string, out, diagnostic io.Writer) int {
	var wire []byte
	var err error
	// The optional DB credential belongs to this command, never to the input document.
	profile, trace := "", ""
	if len(args) == 5 && args[0] == "approve" && args[3] == "--audit" {
		profile = args[4]
		args = args[:3]
	} else if (len(args) == 7 || len(args) == 8) && args[0] == "verify" && args[5] == "--audit" {
		profile = args[6]
		if len(args) == 8 {
			trace = args[7]
		}
		args = args[:5]
	} else if len(args) > 0 && (args[0] == "approve" || args[0] == "verify") {
		return runEvidence(ctx, args, out, diagnostic, "", "")
	}
	if len(args) > 0 && (args[0] == "approve" || args[0] == "verify") {
		if profile == "" || len(trace) > 160 {
			return 2
		}
		return runEvidence(ctx, args, out, diagnostic, profile, trace)
	}
	switch {
	case len(args) >= 1 && strings.HasPrefix(args[0], "audit-"):
		err = auditCommand(ctx, args, out)
		if err == nil {
			return 0
		}
	case len(args) == 1 && args[0] == "--help":
		usage(out)
		return 0
	case len(args) == 2 && (args[0] == "once" || args[0] == "watch"):
		for {
			round, cancel := context.WithTimeout(ctx, 25*time.Second)
			wire, err = observe(round, args[1])
			cancel()
			if args[0] == "once" {
				break
			}
			if ctx.Err() != nil {
				return 0
			}
			if err != nil {
				fmt.Fprintln(diagnostic, err)
			} else if _, err = fmt.Fprintln(out, string(wire)); err != nil {
				return 1
			}
			select {
			case <-ctx.Done():
				return 0
			case <-time.After(15 * time.Second):
			}
		}
	default:
		usage(diagnostic)
		return 2
	}
	if err != nil {
		fmt.Fprintln(diagnostic, err)
		return 1
	}
	if _, err = fmt.Fprintln(out, string(wire)); err != nil {
		return 1
	}
	return 0
}

func main() {
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	code := run(ctx, os.Args[1:], os.Stdout, os.Stderr)
	cancel()
	os.Exit(code)
}

// runEvidence preserves the offline commands. In audited mode it records a
// bounded verdict before releasing any signed output to the caller.
func runEvidence(ctx context.Context, args []string, out, diagnostic io.Writer, profile, trace string) int {
	now := time.Now().UTC()
	var target app.Target
	var wire []byte
	var err error
	var kind string
	payload := map[string]any{"trace": trace}
	switch {
	case len(args) == 3 && args[0] == "approve":
		kind = "approval_result"
		k, e := key(args[2], true)
		if read(args[1], &target) != nil || !target.Valid() || e != nil {
			err = rejected
			break
		}
		wire, err = sign(ctx, approvalType, approval{target, now, now.Add(24 * time.Hour)}, k)
	case len(args) == 5 && args[0] == "verify":
		kind = "verification_result"
		var t trust
		raw, e := secureprofile.Read(args[2], limit)
		g, parseErr := strconv.ParseInt(args[4], 10, 64)
		if e == nil {
			payload["report_digest"] = releasecrypto.Digest(raw)
		}
		if len(args[3]) <= 128 {
			payload["requestUID"] = args[3]
		}
		payload["generation"] = g
		if read(args[1], &t) != nil || e != nil || parseErr != nil {
			err = rejected
			break
		}
		target = t.Target
		var r app.Report
		r, err = verify(ctx, t, raw, args[3], g, now)
		if err == nil {
			wire, err = json.Marshal(r)
		}

	default:
		usage(diagnostic)
		return 2
	}
	if profile != "" {
		subject := "unavailable"
		if target.Valid() {
			subject = target.Cluster + "/" + target.Namespace + "/" + target.Deployment
			payload["target"] = target
		}
		payload["passed"] = err == nil
		if err == nil {
			payload["output_digest"] = releasecrypto.Digest(wire)
		}
		if _, e := appendAudit(ctx, profile, kind, subject, payload); e != nil {
			fmt.Fprintln(diagnostic, e)
			return 1
		}
	}
	if err != nil {
		fmt.Fprintln(diagnostic, err)
		return 1
	}
	if _, err = fmt.Fprintln(out, string(wire)); err != nil {
		return 1
	}
	return 0
}
