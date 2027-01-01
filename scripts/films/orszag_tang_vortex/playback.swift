import AVFoundation
import Foundation

for path in CommandLine.arguments.dropFirst() {
    let source = AVURLAsset(url: URL(fileURLWithPath:path))
    let playable = try await source.load(.isPlayable)
    precondition(playable)
    let tracks = try await source.loadTracks(withMediaType: .video)
    let reader = try AVAssetReader(asset: source)
    let output = AVAssetReaderTrackOutput(track: tracks[0], outputSettings:[
        kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange])
    output.alwaysCopiesSampleData = false
    reader.add(output)
    precondition(reader.startReading())
    var i = 0
    while let sample = output.copyNextSampleBuffer() {
        let t = CMSampleBufferGetPresentationTimeStamp(sample).seconds
        precondition(abs(t-Double(i)/24.0)<1e-6)
        precondition(CMSampleBufferGetImageBuffer(sample) != nil)
        i += 1
    }
    precondition(reader.status == .completed && i==480)
    print(source.url.lastPathComponent, "playable with",i,"video frames in presentation order")
}
