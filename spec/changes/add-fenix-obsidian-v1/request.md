【立项指令 · 2026-12-23】
定稿，建立fenix-obsidian工程，将设计提交到fenix框架立项开发

【原始需求 · 2026-12-23】
创建一个fenix-obsidian项目：以obsidian作为资料库，驱动dsh中最个人资料的查询。要求：1.资料库的代码内容放在github上，但是资料本身包含个人信息。存储在本地，不入github。本地有一块usb的外接磁盘，资料放在那块磁盘上，要求在任何安装好fenix-obsidian项目的harness中，都可以查询资料。2.以通用skill形式，支持多种harness，默认至少包括claude code和dsh。3.查询途径有两种，一种是直接本地查询，一种是通过远程服务（有一个server.icyfenix.cn是frp服务，指向本机地址）查询。4.obsidian有官方的cli和大量做个人资料库的指引，可以利用起来。5.要有资料库的查看界面（将obsidian直接在网页上呈现）

【需求修正 · 2026-12-23】
1、Python 直接扫 .md 的方案不可行，至少不能覆盖全部场景。我会将大量word、ppt、pdf、网页片段等内容放到资料库，未来甚至可能支持图片与视频，必要的索引和检索（如bm25）是需要支持的。2、关于安全问题，你要设计一套鉴权机制来解决。3、我的目标是在任何地方，能通过网页（http://home.icyfenix.cn:3080/）、本地的dsh（或者claude或其他harness）来访问资料库的信息。你例子中给出的问题就是一种可能的问题，另一种场景是我会要求资料库在大量PPT、PDF中找到并整理我查询的内容，此时可能会综合多个被召回的信息来生成回答。

【立项时已定稿的设计文档】
docs/superpowers/specs/2026-12-23-fenix-obsidian-design.md
