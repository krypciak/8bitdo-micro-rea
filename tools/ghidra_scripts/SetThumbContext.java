// Pre-analysis script: mark the whole raw image as Thumb (TMode=1).
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.Register;
import ghidra.program.model.mem.MemoryBlock;
import java.math.BigInteger;

public class SetThumbContext extends GhidraScript {
    public void run() throws Exception {
        Register tmode = currentProgram.getProgramContext().getRegister("TMode");
        if (tmode == null) {
            println("No TMode register for this language");
            return;
        }
        for (MemoryBlock block : currentProgram.getMemory().getBlocks()) {
            if (!block.isExecute()) continue;
            Address start = block.getStart();
            Address end = block.getEnd();
            // Set whole block; one address at a time avoids overlap conflicts at edges.
            currentProgram.getProgramContext().setValue(tmode, start, end, BigInteger.ONE);
            println("set TMode=1 on " + start + ".." + end);
        }
    }
}
