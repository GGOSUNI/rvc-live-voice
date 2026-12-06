// RVC 실시간 목소리 실행 파일 — 같은 폴더의 runtime\pythonw.exe 로 start.py 를 창 없이 켠다.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Launcher
{
    [STAThread]
    static void Main()
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(dir, "runtime", "pythonw.exe");
        if (!File.Exists(py) || !File.Exists(Path.Combine(dir, "start.py")))
        {
            MessageBox.Show("이 파일은 RVC 폴더 안(runtime 폴더 옆)에 있어야 켜집니다.\n\n지금 위치: " + dir,
                "RVC 실시간 목소리", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }
        var psi = new ProcessStartInfo(py, "-I start.py")
        {
            WorkingDirectory = dir,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        Process.Start(psi);
    }
}
