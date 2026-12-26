{
    comments: [{ parentCommentId: 0, content: $content, commentType: 1 }],
    threadContext: {
      filePath: ($path | sub("^//"; "/")),
      rightFileStart: { line: $sl, offset: 1 },
      rightFileEnd:   { line: $el, offset: 1 }
    },
    status: "active"
  }
