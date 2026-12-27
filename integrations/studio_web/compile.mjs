// Compiles the Python files of a ZIP archive with the Pyodide runtime that will run them, so the
// browser does not have to. Call: node compile.mjs RUNTIME_FOLDER IN.zip OUT.zip

import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [folder, given, made] = process.argv.slice(2);
const { loadPyodide } = await import(pathToFileURL(resolve(folder, "pyodide.mjs")).href);
const python = await loadPyodide({ indexURL: `${resolve(folder)}/` });
python.FS.writeFile("/in.zip", readFileSync(given));
python.runPython(`
import compileall, pathlib, py_compile, zipfile
with zipfile.ZipFile("/in.zip") as archive:
    archive.extractall("/app")
compileall.compile_dir("/app", quiet=2, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
with zipfile.ZipFile("/out.zip", "w", zipfile.ZIP_STORED) as archive:
    for path in sorted(pathlib.Path("/app").rglob("*")):
        if path.is_file():
            archive.write(path, path.relative_to("/app").as_posix())
`);
writeFileSync(made, python.FS.readFile("/out.zip"));
process.exit(0);
