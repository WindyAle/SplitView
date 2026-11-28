import tkinter as tk

from splitview.ui.main_window import MainWindow


def main() -> int:
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()
    return 0