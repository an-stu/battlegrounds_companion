#!/usr/bin/env swift
import AppKit
import Foundation

struct Card {
    let id: String
    let name: String
    let attack: String
    let health: String
    let effect: String
}

let cards = [
    Card(id: "BG31_330", name: "厄运先知 · 金色", attack: "4", health: "2", effect: "战吼：下一张酒馆法术消耗的铸币减少（2）枚。"),
    Card(id: "BG35_814", name: "血色幸存飞龙 · 金色", attack: "6", health: "6", effect: "攻击力达到6点时，获得圣盾。"),
    Card(id: "BG20_100", name: "剃刀沼泽地卜师 · 金色", attack: "4", health: "2", effect: "战吼：获取4张鲜血宝石。"),
]

let project = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
let cache = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Caches/Battlegrounds Companion/card-images/golden")
let frameRoot = project.appendingPathComponent("assets/minion-frame")
let output = project.appendingPathComponent("preview/golden-minions.png")

func load(_ url: URL) -> NSImage {
    guard let value = NSImage(contentsOf: url) else { fatalError("Missing image: \(url.path)") }
    return value
}

func drawText(_ text: String, rect: NSRect, size: CGFloat, color: NSColor, weight: NSFont.Weight = .bold) {
    let paragraph = NSMutableParagraphStyle()
    paragraph.alignment = .center
    paragraph.lineBreakMode = .byWordWrapping
    let attributes: [NSAttributedString.Key: Any] = [
        .font: NSFont.systemFont(ofSize: size, weight: weight),
        .foregroundColor: color,
        .strokeWidth: -2,
        .strokeColor: NSColor.black,
        .paragraphStyle: paragraph,
    ]
    text.draw(in: rect, withAttributes: attributes)
}

func render(_ card: Card) -> NSImage {
    let result = NSImage(size: NSSize(width: 300, height: 350))
    result.lockFocus()
    NSColor.clear.setFill()
    NSRect(x: 0, y: 0, width: 300, height: 350).fill()

    let artURL = ["jpg", "png"].map { cache.appendingPathComponent("\(card.id).\($0)") }
        .first { FileManager.default.fileExists(atPath: $0.path) }!
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath(ovalIn: NSRect(x: 55, y: 55, width: 190, height: 256)).addClip()
    load(artURL).draw(in: NSRect(x: 10, y: 60, width: 280, height: 250))
    NSGraphicsContext.restoreGraphicsState()

    let rect = NSRect(x: 0, y: 0, width: 300, height: 350)
    load(frameRoot.appendingPathComponent("border_premium.png")).draw(in: rect)
    load(frameRoot.appendingPathComponent("stats_premium.png")).draw(in: rect)
    drawText(card.attack, rect: NSRect(x: 45, y: 90, width: 90, height: 45), size: 45, color: .white)
    drawText(card.health, rect: NSRect(x: 165, y: 90, width: 90, height: 45), size: 45, color: .white)
    result.unlockFocus()
    return result
}

let canvas = NSImage(size: NSSize(width: 990, height: 485))
canvas.lockFocus()
NSGradient(colors: [NSColor(calibratedRed: 0.09, green: 0.14, blue: 0.22, alpha: 1), .black])!
    .draw(in: NSRect(x: 0, y: 0, width: 990, height: 485), angle: -22)
for (index, card) in cards.enumerated() {
    let x = CGFloat(30 + index * 320)
    drawText(card.name, rect: NSRect(x: x, y: 447, width: 290, height: 26), size: 17, color: NSColor(calibratedRed: 1, green: 0.84, blue: 0.37, alpha: 1))
    render(card).draw(in: NSRect(x: x, y: 91, width: 300, height: 350))
    drawText(card.effect, rect: NSRect(x: x + 10, y: 18, width: 280, height: 60), size: 14, color: NSColor(calibratedRed: 0.96, green: 0.88, blue: 0.69, alpha: 1), weight: .medium)
}
canvas.unlockFocus()

guard let tiff = canvas.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiff),
      let png = bitmap.representation(using: .png, properties: [:]) else {
    fatalError("Unable to encode preview")
}
try FileManager.default.createDirectory(at: output.deletingLastPathComponent(), withIntermediateDirectories: true)
try png.write(to: output, options: .atomic)
print(output.path)
