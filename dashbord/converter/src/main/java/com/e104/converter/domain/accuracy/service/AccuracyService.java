package com.e104.converter.domain.accuracy.service;

import com.e104.converter.domain.accuracy.dto.AccuracyReportDTO;
import com.e104.converter.domain.accuracy.dto.AccuracySummaryDTO;
import com.e104.converter.domain.accuracy.dto.EvaluateRequestDTO;
import com.e104.converter.domain.accuracy.dto.FrameComparisonDTO;
import com.e104.converter.domain.accuracy.dto.PartAccuracyDTO;
import com.e104.converter.domain.accuracy.dto.VideoAccuracyDTO;
import com.e104.converter.domain.accuracy.dto.VideoInfoDTO;
import com.e104.converter.domain.inference.dto.OpenPoseResponseDTO;
import com.e104.converter.domain.inference.dto.RecordRequestDTO;
import com.e104.converter.domain.inference.dto.RecordResponseDTO;
import com.e104.converter.domain.inference.service.KeypointConvertService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

@Service
@RequiredArgsConstructor
public class AccuracyService {

    private static final Path STATIC_ROOT = Paths.get("src", "main", "resources", "static");
    private static final double PCK_THRESHOLD_PX = 20.0;
    private static final int COMPARISON_SAMPLE_COUNT = 12;

    private final KeypointConvertService keypointConvertService;
    private final ObjectMapper objectMapper;

    public List<VideoInfoDTO> getVideos() {
        if (!Files.exists(STATIC_ROOT)) {
            return List.of();
        }

        try {
            return Files.walk(STATIC_ROOT)
                    .filter(path -> Files.isRegularFile(path) && path.getFileName().toString().endsWith(".mp4"))
                    .sorted(Comparator.comparing(path -> path.getFileName().toString()))
                    .map(this::toVideoInfo)
                    .toList();
        } catch (IOException e) {
            throw new IllegalStateException("Failed to scan video files", e);
        }
    }

    public VideoAccuracyDTO evaluate(EvaluateRequestDTO request) {
        if (request.getFrames() == null || request.getFrames().isEmpty()) {
            throw new IllegalArgumentException("frames must not be empty");
        }

        RecordResponseDTO converted = keypointConvertService.convertAll(new RecordRequestDTO(request.getFrames()));
        List<OpenPoseResponseDTO> predictedFrames = converted.getFrames();
        List<OpenPoseResponseDTO> labelFrames = loadLabelFrames(request.getVideoName());

        if (labelFrames.isEmpty()) {
            throw new IllegalArgumentException("No label frames found for " + request.getVideoName());
        }

        return compareVideo(request.getVideoName(), predictedFrames, labelFrames);
    }

    public AccuracyReportDTO summarize(List<VideoAccuracyDTO> videos) {
        return AccuracyReportDTO.builder()
                .summary(buildSummary(videos))
                .videos(videos)
                .build();
    }

    private VideoInfoDTO toVideoInfo(Path videoPath) {
        String fileName = videoPath.getFileName().toString();
        String name = fileName.substring(0, fileName.length() - ".mp4".length());

        return VideoInfoDTO.builder()
                .name(name)
                .fileName(fileName)
                .url(toStaticUrl(videoPath))
                .sizeBytes(sizeOf(videoPath))
                .labelFrameCount(countLabelFrames(name))
                .build();
    }

    private String toStaticUrl(Path path) {
        Path relative = STATIC_ROOT.relativize(path);
        String[] segments = relative.toString().replace('\\', '/').split("/");
        StringBuilder url = new StringBuilder();
        for (String segment : segments) {
            url.append('/').append(URLEncoder.encode(segment, StandardCharsets.UTF_8).replace("+", "%20"));
        }
        return url.toString();
    }

    private long sizeOf(Path path) {
        try {
            return Files.size(path);
        } catch (IOException e) {
            return 0L;
        }
    }

    private int countLabelFrames(String videoName) {
        Path labelDir = findLabelDir(videoName);
        if (labelDir == null) return 0;

        try {
            return (int) Files.list(labelDir)
                    .filter(path -> path.getFileName().toString().endsWith("_keypoints.json"))
                    .count();
        } catch (IOException e) {
            return 0;
        }
    }

    private List<OpenPoseResponseDTO> loadLabelFrames(String videoName) {
        Path labelDir = findLabelDir(videoName);
        if (labelDir == null) return List.of();

        try {
            return Files.list(labelDir)
                    .filter(path -> path.getFileName().toString().endsWith("_keypoints.json"))
                    .sorted(Comparator.comparing(path -> path.getFileName().toString()))
                    .map(this::readOpenPoseFile)
                    .toList();
        } catch (IOException e) {
            throw new IllegalStateException("Failed to load label frames for " + videoName, e);
        }
    }

    private Path findLabelDir(String videoName) {
        if (!Files.exists(STATIC_ROOT)) return null;

        try {
            return Files.walk(STATIC_ROOT)
                    .filter(Files::isDirectory)
                    .filter(path -> path.getFileName().toString().equals(videoName))
                    .findFirst()
                    .orElse(null);
        } catch (IOException e) {
            throw new IllegalStateException("Failed to scan label directories", e);
        }
    }

    private OpenPoseResponseDTO readOpenPoseFile(Path path) {
        try {
            JsonNode root = objectMapper.readTree(path.toFile());
            JsonNode people = root.path("people");
            JsonNode personNode = people.isArray() ? people.path(0) : people;

            OpenPoseResponseDTO.OpenPosePerson person = OpenPoseResponseDTO.OpenPosePerson.builder()
                    .personId(personNode.path("person_id").asInt(-1))
                    .poseKeypoints2d(toDoubleList(personNode.path("pose_keypoints_2d")))
                    .faceKeypoints2d(toDoubleList(personNode.path("face_keypoints_2d")))
                    .handLeftKeypoints2d(toDoubleList(personNode.path("hand_left_keypoints_2d")))
                    .handRightKeypoints2d(toDoubleList(personNode.path("hand_right_keypoints_2d")))
                    .poseKeypoints3d(toDoubleList(personNode.path("pose_keypoints_3d")))
                    .faceKeypoints3d(toDoubleList(personNode.path("face_keypoints_3d")))
                    .handLeftKeypoints3d(toDoubleList(personNode.path("hand_left_keypoints_3d")))
                    .handRightKeypoints3d(toDoubleList(personNode.path("hand_right_keypoints_3d")))
                    .build();

            return OpenPoseResponseDTO.builder()
                    .version(root.path("version").asDouble(1.3))
                    .people(List.of(person))
                    .build();
        } catch (IOException e) {
            throw new IllegalStateException("Failed to parse label file " + path, e);
        }
    }

    private List<Double> toDoubleList(JsonNode node) {
        List<Double> values = new ArrayList<>();
        if (node == null || !node.isArray()) return values;
        node.forEach(value -> values.add(value.asDouble()));
        return values;
    }

    private VideoAccuracyDTO compareVideo(
            String videoName,
            List<OpenPoseResponseDTO> predictedFrames,
            List<OpenPoseResponseDTO> labelFrames
    ) {
        PartAccumulator pose = new PartAccumulator("pose");
        PartAccumulator face = new PartAccumulator("face");
        PartAccumulator leftHand = new PartAccumulator("leftHand");
        PartAccumulator rightHand = new PartAccumulator("rightHand");

        int compared = Math.min(labelFrames.size(), predictedFrames.size());
        for (int labelIndex = 0; labelIndex < compared; labelIndex++) {
            int predictedIndex = matchFrameIndex(labelIndex, labelFrames.size(), predictedFrames.size());
            OpenPoseResponseDTO.OpenPosePerson pred = firstPerson(predictedFrames.get(predictedIndex));
            OpenPoseResponseDTO.OpenPosePerson label = firstPerson(labelFrames.get(labelIndex));
            if (pred == null || label == null) continue;

            pose.add(pred.getPoseKeypoints2d(), label.getPoseKeypoints2d());
            face.add(pred.getFaceKeypoints2d(), label.getFaceKeypoints2d());
            leftHand.add(pred.getHandLeftKeypoints2d(), label.getHandLeftKeypoints2d());
            rightHand.add(pred.getHandRightKeypoints2d(), label.getHandRightKeypoints2d());
        }

        PartAccuracyDTO poseResult = pose.toDto();
        PartAccuracyDTO faceResult = face.toDto();
        PartAccuracyDTO leftResult = leftHand.toDto();
        PartAccuracyDTO rightResult = rightHand.toDto();
        List<PartAccuracyDTO> parts = List.of(poseResult, faceResult, leftResult, rightResult);

        return VideoAccuracyDTO.builder()
                .videoName(videoName)
                .mediaPipeFrameCount(predictedFrames.size())
                .labelFrameCount(labelFrames.size())
                .comparedFrameCount(compared)
                .overallAccuracy(weightedAccuracy(parts))
                .overallMpjpe(weightedMpjpe(parts))
                .pose(poseResult)
                .face(faceResult)
                .leftHand(leftResult)
                .rightHand(rightResult)
                .comparisonFrames(buildComparisonFrames(predictedFrames, labelFrames, compared))
                .build();
    }

    private List<FrameComparisonDTO> buildComparisonFrames(
            List<OpenPoseResponseDTO> predictedFrames,
            List<OpenPoseResponseDTO> labelFrames,
            int compared
    ) {
        if (compared <= 0) return List.of();

        List<FrameComparisonDTO> frames = new ArrayList<>();
        int sampleCount = Math.min(COMPARISON_SAMPLE_COUNT, compared);

        for (int sampleIndex = 0; sampleIndex < sampleCount; sampleIndex++) {
            int labelIndex = sampleCount == 1
                    ? 0
                    : (int) Math.round(sampleIndex * (compared - 1) / (double) (sampleCount - 1));
            int predictedIndex = matchFrameIndex(labelIndex, labelFrames.size(), predictedFrames.size());

            frames.add(FrameComparisonDTO.builder()
                    .labelFrameIndex(labelIndex)
                    .predictedFrameIndex(predictedIndex)
                    .predicted(predictedFrames.get(predictedIndex))
                    .label(labelFrames.get(labelIndex))
                    .build());
        }

        return frames;
    }

    private int matchFrameIndex(int labelIndex, int labelCount, int predictedCount) {
        if (predictedCount <= 1 || labelCount <= 1) return 0;
        return (int) Math.round(labelIndex * (predictedCount - 1) / (double) (labelCount - 1));
    }

    private OpenPoseResponseDTO.OpenPosePerson firstPerson(OpenPoseResponseDTO frame) {
        if (frame.getPeople() == null || frame.getPeople().isEmpty()) return null;
        return frame.getPeople().get(0);
    }

    private AccuracySummaryDTO buildSummary(List<VideoAccuracyDTO> videos) {
        return AccuracySummaryDTO.builder()
                .videoCount(videos.size())
                .overallAccuracy(avg(videos.stream().mapToDouble(VideoAccuracyDTO::getOverallAccuracy).toArray()))
                .overallMpjpe(avg(videos.stream().mapToDouble(VideoAccuracyDTO::getOverallMpjpe).toArray()))
                .poseAccuracy(avg(videos.stream().mapToDouble(v -> v.getPose().getAccuracy()).toArray()))
                .faceAccuracy(avg(videos.stream().mapToDouble(v -> v.getFace().getAccuracy()).toArray()))
                .leftHandAccuracy(avg(videos.stream().mapToDouble(v -> v.getLeftHand().getAccuracy()).toArray()))
                .rightHandAccuracy(avg(videos.stream().mapToDouble(v -> v.getRightHand().getAccuracy()).toArray()))
                .build();
    }

    private double avg(double[] values) {
        if (values.length == 0) return 0.0;
        double sum = 0.0;
        for (double value : values) sum += value;
        return round(sum / values.length);
    }

    private double weightedAccuracy(List<PartAccuracyDTO> parts) {
        int total = parts.stream().mapToInt(PartAccuracyDTO::getTotalKeypoints).sum();
        int matched = parts.stream().mapToInt(PartAccuracyDTO::getMatchedKeypoints).sum();
        if (total == 0) return 0.0;
        return round(matched * 100.0 / total);
    }

    private double weightedMpjpe(List<PartAccuracyDTO> parts) {
        int total = parts.stream().mapToInt(PartAccuracyDTO::getTotalKeypoints).sum();
        if (total == 0) return 0.0;

        double weighted = 0.0;
        for (PartAccuracyDTO part : parts) {
            weighted += part.getMpjpe() * part.getTotalKeypoints();
        }
        return round(weighted / total);
    }

    private double round(double value) {
        return Math.round(value * 100.0) / 100.0;
    }

    private static class PartAccumulator {
        private final String part;
        private int total;
        private int matched;
        private double errorSum;
        private int errorCount;

        private PartAccumulator(String part) {
            this.part = part;
        }

        private void add(List<Double> predicted, List<Double> label) {
            if (predicted == null || label == null) return;
            int length = Math.min(predicted.size(), label.size());

            for (int i = 0; i + 2 < length; i += 3) {
                double gtConfidence = label.get(i + 2);
                if (gtConfidence <= 0) continue;

                total++;
                double predConfidence = predicted.get(i + 2);
                if (predConfidence <= 0) continue;

                double dx = predicted.get(i) - label.get(i);
                double dy = predicted.get(i + 1) - label.get(i + 1);
                double distance = Math.sqrt(dx * dx + dy * dy);
                errorSum += distance;
                errorCount++;

                if (distance <= PCK_THRESHOLD_PX) {
                    matched++;
                }
            }
        }

        private PartAccuracyDTO toDto() {
            double accuracy = total == 0 ? 0.0 : Math.round(matched * 10000.0 / total) / 100.0;
            double mpjpe = errorCount == 0 ? 0.0 : Math.round(errorSum * 100.0 / errorCount) / 100.0;
            return PartAccuracyDTO.builder()
                    .part(part)
                    .totalKeypoints(total)
                    .matchedKeypoints(matched)
                    .accuracy(accuracy)
                    .mpjpe(mpjpe)
                    .build();
        }
    }
}
