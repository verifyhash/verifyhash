"use strict";

// ---------------------------------------------------------------------------------------------------
// T-VHNPM.1 — NPM STOREFRONT METADATA GATE: both published manifests must carry the four fields npm's
// package page is built from — `homepage`, `repository`, `bugs`, `keywords`.
//
// WHY THIS TEST EXISTS
//   The defect it guards is INVISIBLE FROM INSIDE THE REPO. README.md's links are overwhelmingly
//   RELATIVE (`docs/…`, `examples/…`), which resolve perfectly on GitHub, so nothing in a checkout can
//   notice them breaking. npmjs.com renders the same README but resolves relative links against the
//   manifest's `repository` field — so with `repository` absent, every relative link on the package
//   page points nowhere, and `homepage` absent leaves no route back to the product site at all. That
//   is what happened to the root `verifyhash` manifest: measured 2026-07-31 from outside the repo,
//   `npm view verifyhash` reported homepage/repository/bugs/keywords all null, while the sibling
//   `verify-vh` — same repo, same publisher — carried all four correctly.
//
//   THAT ASYMMETRY IS THE POINT, and it is why this suite asserts the PAIR rather than the root alone:
//   one manifest drifting away from the other is the exact failure mode, and a guard watching only one
//   side can be satisfied while the other side rots. Both manifests are checked by the same rules.
//
// SCOPE: this asserts the COMMITTED MANIFESTS ONLY. It says nothing about what npmjs.com currently
// serves — published versions are immutable, so registry metadata changes only when a NEW version is
// published, which is a human/supervisor action outside this repo's test surface.
//
// Offline, no network, no spawn: reads two JSON files from the working tree.
// ---------------------------------------------------------------------------------------------------

const { expect } = require("chai");
const fs = require("fs");
const path = require("path");

const REPO = path.resolve(__dirname, "..");

// The one project every published manifest here must name. Kept as a literal so a copy-paste of some
// other project's repository block (a plausible way to "fix" a missing field) fails loudly.
const PROJECT_SLUG = "verifyhash/verifyhash";

// The two published manifests, by path: package.json (the root `verifyhash` package) and
// verifier/package.json (the sibling `verify-vh` package, published from verifier/).
const ROOT_PKG = path.join(REPO, "package.json");
const VERIFIER_PKG = path.join(REPO, "verifier/package.json");

// The two manifests that are actually published to npm from this repo.
const MANIFESTS = [
  { label: "root (verifyhash)", file: ROOT_PKG, name: "verifyhash" },
  { label: "verifier (verify-vh)", file: VERIFIER_PKG, name: "verify-vh" },
];

function readManifest(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

// npm accepts `bugs`/`repository` as either a string or an object with a `url`. Normalize to the URL
// string so both spellings are held to the same standard instead of one of them slipping through.
function urlOf(field) {
  if (typeof field === "string") return field;
  if (field && typeof field === "object" && typeof field.url === "string") return field.url;
  return null;
}

describe("npm storefront metadata (both published manifests)", function () {
  for (const m of MANIFESTS) {
    describe(m.label, function () {
      let pkg;

      before(function () {
        expect(fs.existsSync(m.file), `${m.file} must exist`).to.equal(true);
        pkg = readManifest(m.file);
        expect(pkg.name, "manifest identifies the expected package").to.equal(m.name);
      });

      it("declares a non-empty homepage that is an http(s) URL", function () {
        expect(pkg.homepage, "homepage must be present").to.be.a("string");
        expect(pkg.homepage.trim(), "homepage must be non-empty").to.not.equal("");
        expect(
          /^https?:\/\/\S+$/.test(pkg.homepage.trim()),
          `homepage must be an http(s) URL, got ${JSON.stringify(pkg.homepage)}`
        ).to.equal(true);
      });

      it("declares a repository whose URL is https and names this project", function () {
        expect(pkg.repository, "repository must be present").to.not.equal(undefined);
        const url = urlOf(pkg.repository);
        expect(url, "repository must carry a URL (string form, or {url})").to.be.a("string");
        expect(url.trim(), "repository URL must be non-empty").to.not.equal("");
        // npm resolves README-relative links against this URL, so the scheme matters: a git@ / ssh
        // form is accepted by npm as a manifest value but does not give the storefront a browsable
        // base. Require the https spelling (bare or git+ prefixed).
        expect(
          /^(git\+)?https:\/\//.test(url.trim()),
          `repository URL must be https:// or git+https://, got ${JSON.stringify(url)}`
        ).to.equal(true);
        expect(
          url.indexOf(PROJECT_SLUG) >= 0,
          `repository URL must name ${PROJECT_SLUG}, got ${JSON.stringify(url)}`
        ).to.equal(true);
      });

      it("declares a non-empty bugs URL", function () {
        expect(pkg.bugs, "bugs must be present").to.not.equal(undefined);
        const url = urlOf(pkg.bugs);
        expect(url, "bugs must carry a URL (string form, or {url})").to.be.a("string");
        expect(url.trim(), "bugs URL must be non-empty").to.not.equal("");
        expect(
          /^https?:\/\/\S+$/.test(url.trim()),
          `bugs URL must be an http(s) URL, got ${JSON.stringify(url)}`
        ).to.equal(true);
      });

      it("declares keywords as a non-empty array of non-empty strings", function () {
        expect(Array.isArray(pkg.keywords), "keywords must be an array").to.equal(true);
        expect(pkg.keywords.length, "keywords must be non-empty").to.be.greaterThan(0);
        for (const k of pkg.keywords) {
          expect(k, "each keyword must be a string").to.be.a("string");
          expect(k.trim(), "no blank keyword").to.not.equal("");
        }
        // No duplicates: a duplicate is dead weight on a search surface with a hard cap.
        expect(new Set(pkg.keywords).size, "keywords must be unique").to.equal(pkg.keywords.length);
      });
    });
  }

  // ---------------------------------------------------------------------------------------------
  // Per-manifest specifics: `repository.directory` tells npm WHERE in the monorepo the package lives.
  // verify-vh is published from verifier/ and must say so; the root package IS the repo root and must
  // omit the key entirely (a stray "." or "root" makes npm resolve README links one level too deep).
  // ---------------------------------------------------------------------------------------------
  describe("monorepo directory pointers", function () {
    it("the root manifest omits repository.directory", function () {
      const root = readManifest(ROOT_PKG);
      expect(
        typeof root.repository === "object" && root.repository !== null,
        "root repository must be the object form, mirroring verify-vh"
      ).to.equal(true);
      expect(root.repository.type, "root repository.type").to.equal("git");
      expect(
        Object.prototype.hasOwnProperty.call(root.repository, "directory"),
        "root package is published from the repo root — repository.directory must be absent, not '.'"
      ).to.equal(false);
    });

    it("the verifier manifest points at verifier/", function () {
      const v = readManifest(VERIFIER_PKG);
      expect(v.repository.directory, "verify-vh is published from verifier/").to.equal("verifier");
    });
  });

  // Keyword hygiene on the root package: npm shows a bounded set and rewards precision, so cap the
  // list. The truthfulness of each term is a human judgement recorded in the task, not machine-checked.
  describe("root keyword hygiene", function () {
    it("keeps the root keyword list between 6 and 12 terms", function () {
      const root = readManifest(ROOT_PKG);
      expect(root.keywords.length, "6-12 keywords").to.be.within(6, 12);
    });
  });
});
