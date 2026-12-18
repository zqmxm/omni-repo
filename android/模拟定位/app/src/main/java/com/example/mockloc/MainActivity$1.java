package com.example.mockloc;
 class MainActivity$1 implements android.content.DialogInterface$OnClickListener {
    final synthetic com.example.mockloc.MainActivity this$0;

    MainActivity$1(com.example.mockloc.MainActivity p1)
    {
        this.this$0 = p1;
        return;
    }

    public void onClick(android.content.DialogInterface p2, int p3)
    {
        com.example.mockloc.MainActivity.access$000(this.this$0);
        if (!com.example.mockloc.MainActivity.access$100(this.this$0)) {
            android.widget.Toast.makeText(this.this$0, "\u4ecd\u672a\u9009\u4e2d\uff0c\u8bf7\u5148\u5230\u5f00\u53d1\u8005\u9009\u9879\u91cc\u9009\u4e0a", 1).show();
        } else {
            com.example.mockloc.MainActivity.access$200(this.this$0);
        }
        return;
    }
}
