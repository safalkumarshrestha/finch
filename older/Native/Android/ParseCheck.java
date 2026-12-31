// Syntax only. This tool does not substitute for compiling against the Android SDK.
import com.sun.source.util.JavacTask;
import javax.tools.*;
import java.util.List;
class ParseCheck {
    public static void main(String[] args) throws Exception {
        var compiler=ToolProvider.getSystemJavaCompiler();
        var diagnostics=new DiagnosticCollector<JavaFileObject>();
        try(var files=compiler.getStandardFileManager(diagnostics,null,null)){
            var task=(JavacTask)compiler.getTask(null,files,diagnostics,List.of("-proc:none"),null,files.getJavaFileObjects(args));
            task.parse();
        }
        for(var diag:diagnostics.getDiagnostics()){
            System.out.println(diag);
            if(diag.getKind()==Diagnostic.Kind.ERROR)System.exit(1);
        }
        System.out.println("Java syntax OK: "+args.length+" files.");
    }
}
