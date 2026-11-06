package admissioncodec

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"strconv"
	"strings"
	"unicode/utf8"
)

// ErrEncoding rejects an empty domain or bytes PostgreSQL cannot store as UTF-8.
var ErrEncoding = errors.New("admission codec: nonempty domain and valid UTF-8 required")

// Encode returns owned framed bytes for an explicit domain and ordered fields.
// A nil field encodes SQL NULL; an empty string remains present. The caller
// selects the fixed versioned domain and authoritative fields before hashing.
func Encode(domain string, fields ...*string) ([]byte, error) {
	if domain == "" || !utf8.ValidString(domain) || strings.IndexByte(domain, 0) >= 0 {
		return nil, ErrEncoding
	}
	result := append([]byte(strconv.Itoa(len(domain))+":"), domain...)
	for _, field := range fields {
		if field == nil {
			result = append(result, '-', ':')
			continue
		}
		if !utf8.ValidString(*field) || strings.IndexByte(*field, 0) >= 0 {
			return nil, ErrEncoding
		}
		result = append(result, strconv.Itoa(len(*field))+":"...)
		result = append(result, *field...)
	}
	return result, nil
}

// Digest computes the metadata SHA-256 of Encode's exact bytes. A digest is
// not an authorization, signature or dispatch capability; callers retain its
// domain/version and original fields for independent use-site validation.
func Digest(domain string, fields ...*string) (string, error) {
	data, err := Encode(domain, fields...)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:]), nil
}
