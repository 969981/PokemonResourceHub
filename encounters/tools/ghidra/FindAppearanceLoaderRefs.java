// Read-only exact-build string/xref census. Run on the local analyzed LGPE main.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.program.model.symbol.Reference;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.LinkedHashSet;
import java.util.Set;

public class FindAppearanceLoaderRefs extends GhidraScript {
    private static final long BASE = 0x7100000000L;
    private static final String SHA = "1bf36681a230f8f5d69c1484e5d4af9027a2cdaee6ed7bf517420b65ff03f1b8";
    private static final String[] TOKENS = {
        "poke_appearance_list.bin", "bin/pokemon/table",
        "monsname_hash_param.bin", "personal_total.bin"
    };

    private String hash(Path path) throws Exception {
        MessageDigest d = MessageDigest.getInstance("SHA-256");
        try (InputStream s=Files.newInputStream(path)) {
            byte[] b=new byte[1048576];
            int n;
            while ((n=s.read(b))!=-1) d.update(b,0,n);
        }
        return HexFormat.of().formatHex(d.digest());
    }

    @Override public void run() throws Exception {
        Path exe=Path.of(currentProgram.getExecutablePath());
        if (currentProgram.getImageBase().getOffset()!=BASE || !SHA.equals(hash(exe)))
            throw new IllegalStateException("unexpected LGPE main");
        long hits=0, refs=0, blocks=0, scanned=0;
        Set<Address> owners=new LinkedHashSet<>();
        for (MemoryBlock block:currentProgram.getMemory().getBlocks()) {
            if (!block.isInitialized() || !block.isRead() || block.isExecute()) continue;
            if (block.getSize()>64L*1024*1024)
                throw new IllegalStateException("unexpected oversized block");
            byte[] data=new byte[(int)block.getSize()];
            int n=currentProgram.getMemory().getBytes(block.getStart(),data);
            if (n!=data.length) throw new IllegalStateException("short block read");
            blocks++; scanned+=n;
            for (String token:TOKENS) {
                byte[] pattern=token.getBytes(StandardCharsets.US_ASCII);
                for (int i=0;i<=data.length-pattern.length;i++) {
                    if ((i&0xffff)==0) monitor.checkCancelled();
                    if (data[i]!=pattern[0]) continue;
                    boolean equal=true;
                    for (int j=1;j<pattern.length;j++) if (data[i+j]!=pattern[j]) {equal=false;break;}
                    if (!equal) continue;
                    Address hit=block.getStart().add(i);
                    hits++;
                    // Also test the enclosing path string's start, within a bounded ASCII prefix.
                    int start=i;
                    while(start>0 && i-start<512 && data[start-1]>=32 && data[start-1]<127) start--;
                    Set<Address> addresses=new LinkedHashSet<>();
                    addresses.add(hit);addresses.add(block.getStart().add(start));
                    println("STRING\t"+token+"\t"+hit+"\tpath_start="+block.getStart().add(start));
                    for(Address addr:addresses) {
                        ReferenceIterator it=currentProgram.getReferenceManager().getReferencesTo(addr);
                        while(it.hasNext()) {
                            monitor.checkCancelled();
                            Reference r=it.next();refs++;
                            Function owner=currentProgram.getFunctionManager().getFunctionContaining(r.getFromAddress());
                            if(owner!=null) owners.add(owner.getEntryPoint());
                            println("XREF\t"+addr+"\t"+r.getFromAddress()+"\t"+r.getReferenceType()+"\towner="+(owner==null?"none":owner.getEntryPoint()));
                        }
                    }
                }
            }
        }
        for(Address owner:owners) {
            Function f=currentProgram.getFunctionManager().getFunctionAt(owner);
            if(f==null) continue;
            for(Function called:f.getCalledFunctions(monitor))
                println("CALL\t"+owner+"\t"+called.getEntryPoint());
        }
        println("SUMMARY\tblocks="+blocks+"\tbytes="+scanned+"\thits="+hits+"\trefs="+refs+"\towners="+owners.size()+"\tstatus=STATIC_REFS_ONLY");
    }
}
