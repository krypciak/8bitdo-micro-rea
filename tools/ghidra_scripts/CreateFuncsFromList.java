// Post-analysis helper: create functions at VA list (hex per line) using Thumb mode.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.*;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import java.io.*;
import java.math.BigInteger;
import java.nio.file.*;

public class CreateFuncsFromList extends GhidraScript {
    public void run() throws Exception {
        String path = getScriptArgs().length > 0 ? getScriptArgs()[0] : "/tmp/opencode/funcs.txt";
        Register tmode = currentProgram.getProgramContext().getRegister("TMode");
        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        int created = 0, skipped = 0, failed = 0;
        for (String line : Files.readAllLines(Paths.get(path))) {
            line = line.trim();
            if (line.isEmpty()) continue;
            Address addr = toAddr(Long.decode(line));
            if (fm.getFunctionAt(addr) != null) { skipped++; continue; }
            try {
                listing.clearCodeUnits(addr, addr, false);
                currentProgram.getProgramContext().setValue(tmode, addr, addr, BigInteger.ONE);
                DisassembleCommand d = new DisassembleCommand(addr, null, true);
                d.applyTo(currentProgram, monitor);
                CreateFunctionCmd c = new CreateFunctionCmd(addr);
                c.applyTo(currentProgram, monitor);
                if (fm.getFunctionAt(addr) != null) created++; else failed++;
            } catch (Exception e) {
                failed++;
            }
        }
        println("created=" + created + " skipped=" + skipped + " failed=" + failed + " total=" + fm.getFunctionCount());
    }
}
