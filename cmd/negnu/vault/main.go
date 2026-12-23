// Command vault maintains signed, append-only audit checkpoints. Run it in a
// separate trust domain with an exclusive volume. Only the public verification
// key and signed receipts leave the store.
package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

type point struct {
	Entries int64  `json:"entries"`
	Head    string `json:"head"`
}
type statement struct {
	Domain string `json:"domain"`
	point
	Previous point  `json:"previous"`
	Created  string `json:"created"`
}
type receipt struct {
	statement
	Signature []byte `json:"signature"`
}
type proposal struct {
	point
	Previous point `json:"previous"`
}

const domain = "negnu-audit-checkpoint-v1"

var invalid = errors.New("invalid checkpoint, identity or predecessor")

func zero() point { return point{0, strings.Repeat("0", 64)} }
func (p point) valid() bool {
	b, e := hex.DecodeString(p.Head)
	return e == nil && len(b) == 32 && p.Entries >= 0 && (p.Entries != 0 || p == zero())
}
func (s statement) wire() []byte { b, _ := json.Marshal(s); return b }
func (r receipt) verify(pub ed25519.PublicKey) bool {
	return len(pub) == ed25519.PublicKeySize && r.Domain == domain && r.point.valid() && r.Previous.valid() &&
		r.Entries > r.Previous.Entries && ed25519.Verify(pub, r.statement.wire(), r.Signature)
}

// publish uses a same-filesystem hard link for atomic create without replacement.
func publish(dir, name string, data []byte) error {
	f, e := os.CreateTemp(dir, ".pending-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	defer f.Close()
	if _, e = f.Write(data); e != nil {
		return e
	}
	if e = f.Sync(); e != nil {
		return e
	}
	if e = os.Link(f.Name(), filepath.Join(dir, name)); e != nil {
		return e
	}
	d, e := os.Open(dir)
	if e != nil {
		return e
	}
	defer d.Close()
	return d.Sync()
}
func run(action, dir string, input io.Reader, out io.Writer) error {
	if action == "verify" {
		pub, e := os.ReadFile(dir)
		var r receipt
		if e != nil || json.NewDecoder(io.LimitReader(input, 4096)).Decode(&r) != nil || !r.verify(pub) {
			return invalid
		}
		return json.NewEncoder(out).Encode(r)
	}
	lock, e := os.Open(dir)
	if e != nil {
		return e
	}
	defer lock.Close()
	if e = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX); e != nil {
		return e
	}
	if action == "init" {
		_, key, e := ed25519.GenerateKey(rand.Reader)
		if e != nil {
			return e
		}
		if e = publish(dir, "sign.key", key.Seed()); e != nil {
			return e
		}
	}
	seed, e := os.ReadFile(filepath.Join(dir, "sign.key"))
	if e != nil || len(seed) != ed25519.SeedSize {
		return invalid
	}
	key := ed25519.NewKeyFromSeed(seed)
	pub := key.Public().(ed25519.PublicKey)
	if action == "init" || action == "public" {
		_, e = out.Write(pub)
		return e
	}
	entries, e := os.ReadDir(dir)
	if e != nil {
		return e
	}
	prev := zero()
	var last receipt
	for _, entry := range entries {
		if !strings.HasSuffix(entry.Name(), ".json") {
			continue
		}
		data, e := os.ReadFile(filepath.Join(dir, entry.Name()))
		var r receipt
		if e != nil || json.Unmarshal(data, &r) != nil || !r.verify(pub) || r.Previous != prev || entry.Name() != fmt.Sprintf("%020d.json", r.Entries) {
			return invalid
		}
		prev, last = r.point, r
	}
	if action == "put" {
		var p proposal
		if json.NewDecoder(io.LimitReader(input, 4096)).Decode(&p) != nil || !p.point.valid() || p.Previous != prev || p.Entries <= prev.Entries {
			return invalid
		}
		last = receipt{statement: statement{domain, p.point, prev, time.Now().UTC().Format(time.RFC3339Nano)}}
		last.Signature = ed25519.Sign(key, last.statement.wire())
		data, _ := json.Marshal(last)
		if e = publish(dir, fmt.Sprintf("%020d.json", p.Entries), data); e != nil {
			return e
		}
	} else if action != "latest" {
		return invalid
	}
	if last.Entries == 0 {
		return invalid
	}
	return json.NewEncoder(out).Encode(last)
}
func main() {
	if len(os.Args) == 2 && os.Args[1] == "idle" {
		done := make(chan os.Signal, 1)
		signal.Notify(done, syscall.SIGTERM, os.Interrupt)
		<-done
		return
	}
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "vault init|public|put|latest DIR or verify PUBLIC_KEY")
		os.Exit(2)
	}
	if err := run(os.Args[1], os.Args[2], os.Stdin, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
