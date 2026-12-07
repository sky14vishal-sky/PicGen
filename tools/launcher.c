/* Native PicGen launcher.
 *
 * The build script fills in PICGEN_CODE with a Python snippet that adds the
 * repo and the PyQt6 site-packages to sys.path, then starts the app.
 * Being a real executable named "PicGen" makes the macOS app menu say
 * "PicGen" instead of "Python".
 */

#include <Python.h>
#include <stdlib.h>

static const char PICGEN_CODE[] =
    "@PICGEN_CODE@";

int main(int argc, char **argv) {
    if (argc > 1) {
        return Py_BytesMain(argc, argv);
    }
    static char *args[] = {
        (char *)"PicGen", (char *)"-c", (char *)PICGEN_CODE, NULL
    };
    return Py_BytesMain(3, args);
}
