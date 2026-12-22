// Decompile functions at given addresses (or all functions) to a text file
// Usage: analyzeHeadless ... -postScript DecompileList.java [addr ...]
//   env DECOMP_OUT=<file>  (default: stdout)
//   addr: VA in hex or decimal; if omitted, dumps every function.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import java.io.*;

public class DecompileList extends GhidraScript {
    public void run() throws Exception {
        DecompInterface ifc = new DecompInterface();
        ifc.toggleCCode(true);
        ifc.toggleSyntaxTree(false);
        ifc.openProgram(currentProgram);
        FunctionManager fm = currentProgram.getFunctionManager();
        String outPath = System.getenv("DECOMP_OUT");
        PrintWriter pw = outPath != null ? new PrintWriter(new FileWriter(outPath)) : new PrintWriter(System.out, true);
        String[] args = getScriptArgs();
        java.util.List<Function> targets = new java.util.ArrayList<>();
        if (args.length == 0) {
            for (Function f : fm.getFunctions(true)) targets.add(f);
        } else {
            for (String a : args) {
                Address addr = toAddr(Long.decode(a));
                Function f = fm.getFunctionContaining(addr);
                if (f == null) {
                    pw.println("// no function at " + addr);
                } else {
                    targets.add(f);
                }
            }
        }
        for (Function f : targets) {
            pw.println("// ===== FUNC " + f.getEntryPoint() + " " + f.getName() + " =====");
            DecompileResults res = ifc.decompileFunction(f, 60, monitor);
            if (res != null && res.decompileCompleted()) {
                pw.println(res.getDecompiledFunction().getC());
            } else {
                pw.println("// decompile failed: " + (res == null ? "null" : res.getErrorMessage()));
            }
            pw.flush();
        }
        pw.close();
        ifc.dispose();
    }
}
