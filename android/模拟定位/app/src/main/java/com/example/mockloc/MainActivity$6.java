package com.example.mockloc;
 class MainActivity$6 implements android.view.View$OnClickListener {
    final synthetic com.example.mockloc.MainActivity this$0;

    MainActivity$6(com.example.mockloc.MainActivity p1)
    {
        this.this$0 = p1;
        return;
    }

    public void onClick(android.view.View p3)
    {
        try {
            this.this$0.startActivity(new android.content.Intent("android.settings.APPLICATION_DEVELOPMENT_SETTINGS"));
        } catch (android.widget.Toast v3) {
            android.widget.Toast.makeText(this.this$0, "\u6253\u4e0d\u5f00\u5f00\u53d1\u8005\u9009\u9879\uff1a\u8bf7\u624b\u52a8\u5230 \u8bbe\u7f6e \u2192 \u5173\u4e8e\u624b\u673a \u8fde\u70b9\u7248\u672c\u53f7 7 \u6b21", 1).show();
        }
        return;
    }
}
