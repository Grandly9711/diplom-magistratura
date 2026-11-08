// Package strictjson admits bounded exact-schema configuration and signed DTOs.
// It rejects aliases, duplicate/unknown keys, null and invalid Unicode before a
// caller creates capabilities. Decoding proves neither authority nor signatures.
package strictjson

import (
	"bytes"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"reflect"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
)

// ErrJSON returns no trusted value for ambiguous or unsupported wire data.
var ErrJSON = errors.New("strict JSON rejected")

// Decode accepts an exported struct DTO with exact json tags/names, typed slices
// and scalar fields. It replaces dst only on complete success. No map/interface,
// arbitrary custom unmarshaler, case folding or partial merge is supported.
func Decode(data []byte, dst any, limit int) error {
	v := reflect.ValueOf(dst)
	if len(data) == 0 || len(data) > limit || !dsse.ValidJSONEncoding(data) || v.Kind() != reflect.Pointer || v.IsNil() || v.Elem().Kind() != reflect.Struct {
		return ErrJSON
	}
	value := reflect.New(v.Elem().Type()).Elem()
	if decode(data, value) != nil {
		return ErrJSON
	}
	v.Elem().Set(value)
	return nil
}

func decode(data []byte, dst reflect.Value) error {
	if bytes.Equal(bytes.TrimSpace(data), []byte("null")) {
		return ErrJSON
	}
	if dst.Type() == reflect.TypeFor[time.Time]() {
		var text string
		if json.Unmarshal(data, &text) != nil || json.Unmarshal(data, dst.Addr().Interface()) != nil {
			return ErrJSON
		}
		return nil
	}
	switch dst.Kind() {
	case reflect.Struct:
		d := json.NewDecoder(bytes.NewReader(data))
		if token, err := d.Token(); err != nil || token != json.Delim('{') {
			return ErrJSON
		}
		fields := map[string]int{}
		for i := 0; i < dst.NumField(); i++ {
			field := dst.Type().Field(i)
			name := strings.Split(field.Tag.Get("json"), ",")[0]
			if field.PkgPath != "" || name == "-" {
				continue
			}
			if name == "" {
				name = field.Name
			}
			fields[name] = i
		}
		seen := map[string]bool{}
		for d.More() {
			token, err := d.Token()
			name, ok := token.(string)
			i, known := fields[name]
			if err != nil || !ok || !known || seen[name] {
				return ErrJSON
			}
			seen[name] = true
			var raw json.RawMessage
			if d.Decode(&raw) != nil || decode(raw, dst.Field(i)) != nil {
				return ErrJSON
			}
		}
		if token, err := d.Token(); err != nil || token != json.Delim('}') {
			return ErrJSON
		}
		if _, err := d.Token(); err != io.EOF {
			return ErrJSON
		}
		return nil
	case reflect.Slice:
		if dst.Type().Elem().Kind() == reflect.Uint8 {
			var text string
			if json.Unmarshal(data, &text) != nil {
				return ErrJSON
			}
			value, err := base64.StdEncoding.Strict().DecodeString(text)
			if err != nil || base64.StdEncoding.EncodeToString(value) != text {
				return ErrJSON
			}
			dst.SetBytes(value)
			return nil
		}
		var values []json.RawMessage
		if json.Unmarshal(data, &values) != nil || len(values) > 256 {
			return ErrJSON
		}
		out := reflect.MakeSlice(dst.Type(), len(values), len(values))
		for i, value := range values {
			if decode(value, out.Index(i)) != nil {
				return ErrJSON
			}
		}
		dst.Set(out)
		return nil
	case reflect.String, reflect.Bool, reflect.Int, reflect.Int64, reflect.Int32, reflect.Uint16:
		if json.Unmarshal(data, dst.Addr().Interface()) == nil {
			return nil
		}
	}
	return ErrJSON
}
