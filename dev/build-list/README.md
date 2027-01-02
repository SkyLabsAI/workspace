This tool allows a user to define a dune alias for a given list of files. It is meant to be used in combination with `dune build --watch`.

Suppose one is working on a specification for the C++ file `fmdeps/auto/dir/foo.cpp`. One can create an alias `@foo-bar` by listing the relevant files in `build-list/foo-bar.yml`. We may want to list `foo.cpp`, `foo_cpp_spec.v` and a test file `test.v`. We can then compile them with `dune build @foo-bar`.

# Workflow

When starting a specification task, we can use a build list to monitor specific files downstream to find breakages quickly. We may begin by typing the following in a first terminal session:

```
term1 - workspace $ touch build-list/foo-bar.yml
term1 - workspace $ dune build @foo-bar --watch
```

Then we can start writing the code and use a second terminal session to update the build list:

```
term2 - workspace $ touch fmdeps/auto/dir/foo.cpp
term2 - workspace $ echo "- fmdeps/auto/dir/foo.cpp" >> build-list/foo-bar.yml
     #
     #  ... write some code ...
     #
term2 - workspace $ touch fmdeps/auto/dir/foo_cpp_spec.v
term2 - workspace $ echo "- fmdeps/auto/dir/foo_cpp_spec.v" >> build-list/foo-bar.yml
     #
     #  ... write some specifications ...
     #
term2 - workspace $ touch fmdeps/auto/dir/test.v
term2 - workspace $ echo "- fmdeps/auto/dir/test.v" >> build-list/foo-bar.yml
     #
     #  ... write a test case ...
     #
```

When we are satisfied, we commit, push, create a pull request and wait for CI to terminate. Ooops! We broke the build:

```
fmdeps/auto/somewhere-else/unrelated.v: error: something went wrong
fmdeps/auto/some-other-project/that-spec.v: error: this is broken too
```

Back to the drawing board! But now we need to keep our eye on those seemingly unrelated files:

```
term2 - workspace $ echo "- fmdeps/auto/somewhere-else/unrelated.v" >> build-list/foo-bar.yml
term2 - workspace $ echo "- fmdeps/auto/some-other-project/that-spec.v" >> build-list/foo-bar.yml
```

Since `dune build @foo-bar --watch` is still running, as we modify our code and specs, we'll keep getting feed back on the files that we accidentally broke.

# Waiting for files

With `dune build @build-list --watch` running, use a second terminal in the
workspace environment:

```sh
dev/build-list/build-list.py wait
```

This prints the absolute path of `$WORKSPACE/dev/build-list/build-list.yml`,
reads it once, and polls the running Dune server every two seconds. For
`@foo-bar`, use `dev/build-list/build-list.py wait foo-bar`. Use `wait -C DIR`
to override the workspace root.

Each file is reported once. An error in one file does not stop the wait for
the others. Exit status is 0 if all watched files built, 1 if any failed or
Dune stopped responding, and 2 for an invalid or empty list. Aliases, globs
and verbatim dependencies are explicitly skipped because they have no single
output to check. A list with only skipped entries is an error.

The check uses the same file conversions as alias generation, including
`.v` to `.vo`, and checks `_build/default`. A diagnostic on the source or
output takes precedence over an existing artifact. An output older than its
direct source stays pending. This is a file check, not a guarantee that Dune
has rebuilt all dependencies. Cache hits can preserve old timestamps, and a
failure reported only on an unlisted dependency can leave a file pending.

# Other targets

Beside `.v` files, one can add:
 - `.cpp` file names to build their AST;
 -  dune aliases -- include the path to desired alias, put `@` or `@@` in front and put in quotation marks: `- "@fmdeps/auto/test"`
 - directory names -- write the path followed by `/*`
