// Generate Apple Vision FeaturePrint embeddings for the archive.
//
// Usage:
//   swift scripts/vision_embed.swift INPUT.json OUTPUT.f32
//
// INPUT.json is an array of {"id": "...", "file": "/absolute/path.jpg"}.
// OUTPUT.f32 is a row-major little-endian Float32 matrix. The printed JSON
// metadata gives the row count and embedding dimension. Everything runs
// on-device through Vision; no network or downloaded model is involved.

import Foundation
import Vision
import ImageIO
import CoreGraphics

struct Item: Decodable {
    let id: String
    let file: String
}

struct EmbedError: Error, CustomStringConvertible {
    let description: String
}

func loadThumbnail(_ path: String, maxPixel: Int) throws -> CGImage {
    let url = URL(fileURLWithPath: path)
    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else {
        throw EmbedError(description: "cannot open image source: \(path)")
    }
    let options: [CFString: Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceShouldCacheImmediately: true,
        kCGImageSourceThumbnailMaxPixelSize: maxPixel,
    ]
    guard let image = CGImageSourceCreateThumbnailAtIndex(
        source, 0, options as CFDictionary
    ) else {
        throw EmbedError(description: "cannot decode thumbnail: \(path)")
    }
    return image
}

func featureVector(_ image: CGImage) throws -> [Float] {
    let request = VNGenerateImageFeaturePrintRequest()
    request.imageCropAndScaleOption = .scaleFit
    let handler = VNImageRequestHandler(cgImage: image, orientation: .up, options: [:])
    do {
        try handler.perform([request])
    } catch {
        throw EmbedError(description: "Vision request failed: \(error)")
    }
    guard let observation = request.results?.first as? VNFeaturePrintObservation else {
        throw EmbedError(description: "Vision returned no FeaturePrint observation")
    }
    let count = observation.elementCount
    guard count > 0, observation.data.count == count * MemoryLayout<Float>.size else {
        throw EmbedError(
            description: "unexpected FeaturePrint payload: \(observation.elementCount) x \(observation.data.count) bytes"
        )
    }
    let floats = observation.data.withUnsafeBytes { raw -> [Float] in
        Array(raw.bindMemory(to: Float.self))
    }
    return floats
}

func main() throws {
    let args = CommandLine.arguments
    guard args.count == 3 else {
        throw EmbedError(description: "usage: vision_embed.swift INPUT.json OUTPUT.f32")
    }
    let inputURL = URL(fileURLWithPath: args[1])
    let outputURL = URL(fileURLWithPath: args[2])
    let items = try JSONDecoder().decode([Item].self, from: Data(contentsOf: inputURL))
    guard !items.isEmpty else {
        throw EmbedError(description: "input contains no items")
    }

    var vectors: [Float] = []
    var dimension = 0
    vectors.reserveCapacity(items.count * 768)
    let start = Date()

    for (index, item) in items.enumerated() {
        let image = try loadThumbnail(item.file, maxPixel: 1024)
        let vector = try featureVector(image)
        if dimension == 0 {
            dimension = vector.count
        } else if vector.count != dimension {
            throw EmbedError(
                description: "dimension changed at \(item.id): \(vector.count) != \(dimension)"
            )
        }
        vectors.append(contentsOf: vector)
        if index == 0 || (index + 1) % 25 == 0 || index + 1 == items.count {
            let elapsed = Date().timeIntervalSince(start)
            let line = "embedded \(index + 1)/\(items.count) (\(String(format: "%.1f", elapsed))s)"
            FileHandle.standardError.write((line + "\n").data(using: .utf8)!)
        }
    }

    let payload = vectors.withUnsafeBufferPointer { buffer in
        Data(buffer: buffer)
    }
    try payload.write(to: outputURL, options: .atomic)

    let metadata: [String: Any] = [
        "count": items.count,
        "dimensions": dimension,
        "bytes": payload.count,
        "model": "Apple Vision FeaturePrint",
        "revision": VNGenerateImageFeaturePrintRequest.currentRevision,
        "crop": "scaleFit",
        "max_pixel": 1024,
        "elapsed_seconds": (Date().timeIntervalSince(start) * 10).rounded() / 10,
    ]
    let json = try JSONSerialization.data(
        withJSONObject: metadata, options: [.sortedKeys]
    )
    FileHandle.standardOutput.write(json)
    FileHandle.standardOutput.write(Data([0x0A]))
}

do {
    try main()
} catch {
    FileHandle.standardError.write(("error: \(error)\n").data(using: .utf8)!)
    exit(1)
}
